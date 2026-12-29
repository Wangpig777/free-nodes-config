# -*- coding: utf-8 -*-
"""
free_nodes.py — 一键获取全网免费 VPN/代理节点（Python 3.13，纯标准库，零依赖）

用法（在你的 exe 工具里）:
    from free_nodes import fetch_all, test_latency

    nodes, report = fetch_all()          # 并发抓 7 个源，去重
    print(report)                        # 每源成功/失败与条数
    nodes = test_latency(nodes, limit=200)   # 可选：TCP 测延迟并排序

    # 只留低延迟（≤400ms）+ 每30分钟自动更新（推荐，工具箱启动时调一次）:
    from free_nodes import fetch_low_latency, start_auto_refresh
    nodes, report = fetch_low_latency(max_ms=400)
    start_auto_refresh(lambda ns, rp: print(len(ns)), interval_minutes=30)
    for n in nodes:
        print(n["name"], n["type"], n["server"], n["port"], n.get("latency_ms"))

节点 dict 字段: name / type / server / port / source / link(分享链接,可能为None)
                clash(原始 Clash 配置 dict,可能为None) / latency_ms(测速后)
命令行自测:  python free_nodes.py [--latency 50]
"""
from __future__ import annotations

import base64
import concurrent.futures as cf
import html
import json
import os
import re
import socket
import threading
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
LINK_RE = re.compile(r"(?:vmess|vless|ss|ssr|trojan|hysteria2|hy2|tuic|anytls)://[^\s\"'<>]+")

def _fastsocks_urls() -> list[str]:
    out = []
    for d in (date.today(), date.today() - timedelta(days=1)):
        out.append(f"https://fastsocks.github.io/uploads/{d:%Y/%m}/0-{d:%Y%m%d}.yaml")
    return out

# (来源名, 类型 clash|telegram, URL) —— fastsocks 当日文件失败自动试昨日
SOURCES: list[tuple[str, str, str]] = [
    ("节点手册", "clash", "https://jiedianshouce.com/free-nodes/latest.yaml"),
    ("freeip大库", "clash", "https://raw.githubusercontent.com/such757/freeip/main/output/clash.yaml"),
    ("fastsocks每日", "clash", _fastsocks_urls()[0]),
    ("fastsocks昨日", "clash", _fastsocks_urls()[1]),
    ("Telegram @ssrsub", "clash", "https://raw.githubusercontent.com/ssrsub/ssr/master/clash.yaml"),
    ("Telegram @node_pool", "clash", "https://raw.githubusercontent.com/share-daily/node/main/clash.yaml"),
    ("Telegram @ssrsub", "telegram", "https://t.me/s/ssrsub"),
    ("Telegram @dns68", "telegram", "https://t.me/s/dns68"),
    ("Telegram @node_pool", "telegram", "https://t.me/s/node_pool"),
    ("Telegram @freenodedaily", "telegram", "https://t.me/s/freenodedaily"),
]

def _mirrors(url: str) -> list[str]:
    """国内直连兜底：raw.githubusercontent 常被墙，依次试 jsDelivr / gh 代理镜像。"""
    out = [url]
    m = re.match(r"https://raw\.githubusercontent\.com/([^/]+)/([^/]+)/([^/]+)/(.+)", url)
    if m:
        u, repo, branch, path = m.groups()
        out += [
            f"https://cdn.jsdelivr.net/gh/{u}/{repo}@{branch}/{path}",
            f"https://gh-proxy.com/{url}",
            f"https://ghfast.top/{url}",
            f"https://mirror.ghproxy.com/{url}",
        ]
    return out

def _get(url: str, timeout: float = 20) -> str:
    last = None
    for u in _mirrors(url):
        try:
            req = urllib.request.Request(u, headers=UA)
            with urllib.request.urlopen(req, timeout=min(timeout, 12)) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
            continue
    raise last

# ---------- 远程源配置（换源不用换压缩包） ----------
# 把 sources.json 放到一个公开地址（GitHub 仓库 raw / jsDelivr 镜像等），
# 把地址填进 CONFIG_URLS（可填多个镜像，按顺序试），以后源挂了/换源，
# 只改那份 sources.json，工具箱下次抓取自动用新源。
# 也可以不改代码：设置环境变量 FREE_NODES_CONFIG_URL=<sources.json 地址>。
# 远程配置只含来源名/类型/URL，不执行任何代码；拉不到时依次用本地缓存、内置源。
CONFIG_URLS: list[str] = [
    "https://raw.githubusercontent.com/Wangpig777/free-nodes-config/main/sources.json",
    "https://cdn.jsdelivr.net/gh/Wangpig777/free-nodes-config@main/sources.json",
]
CONFIG_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sources_cache.json")
LAST_CONFIG_ORIGIN = "builtin"  # builtin | cache | 远程配置 URL

def _expand_url(url: str) -> str:
    """展开 {today:%Y%m%d} / {yesterday:%Y/%m} 这类日期占位符。"""
    def rep(m):
        d = date.today() if m.group(1) == "today" else date.today() - timedelta(days=1)
        return d.strftime(m.group(2))
    return re.sub(r"\{(today|yesterday):([^}]+)\}", rep, url)

def _valid_sources(data) -> list[tuple[str, str, str]] | None:
    items = data.get("sources") if isinstance(data, dict) else data
    if not isinstance(items, list) or not (1 <= len(items) <= 50):
        return None
    out = []
    for it in items:
        if not isinstance(it, dict):
            return None
        name, kind = str(it.get("name") or ""), str(it.get("kind") or "")
        url = str(it.get("url") or "")
        if not name or kind not in ("clash", "telegram") or not url.startswith("https://"):
            return None
        out.append((name, kind, _expand_url(url)))
    return out

def load_sources(config_urls: list[str] | None = None,
                 timeout: float = 8) -> list[tuple[str, str, str]]:
    """取当前源列表：远程配置 → 本地缓存 → 内置源。结果来源记在 LAST_CONFIG_ORIGIN。"""
    global LAST_CONFIG_ORIGIN
    urls = list(config_urls) if config_urls is not None else list(CONFIG_URLS)
    env_url = os.environ.get("FREE_NODES_CONFIG_URL", "").strip()
    if env_url and env_url not in urls:
        urls.insert(0, env_url)
    for url in urls:
        try:
            text = _get(url, timeout) if url.startswith("https://") else \
                open(url, encoding="utf-8").read()
            sources = _valid_sources(json.loads(text))
            if sources:
                LAST_CONFIG_ORIGIN = url
                try:
                    with open(CONFIG_CACHE, "w", encoding="utf-8") as f:
                        f.write(text)
                except Exception:
                    pass
                return sources
        except Exception:
            continue
    try:
        with open(CONFIG_CACHE, encoding="utf-8") as f:
            sources = _valid_sources(json.load(f))
        if sources:
            LAST_CONFIG_ORIGIN = "cache"
            return sources
    except Exception:
        pass
    LAST_CONFIG_ORIGIN = "builtin"
    return [(name, kind, _expand_url(url)) for name, kind, url in SOURCES]

# ---------- 解析 ----------
def _scalar(v: str):
    v = v.strip().strip(",")
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    try:
        return int(v)
    except ValueError:
        return v

def _parse_flow(entry: str) -> dict:
    """解析 Clash 单行 flow 风格: {name: x, type: ss, server: 1.2.3.4, port: 443, ...}"""
    d, depth, cur, parts = {}, 0, "", []
    for ch in entry.strip().strip("{}"):
        if ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur); cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    for p in parts:
        if ":" in p:
            k, v = p.split(":", 1)
            d[k.strip()] = _scalar(v)
    return d

def parse_clash_yaml(text: str, source: str) -> list[dict]:
    try:
        import yaml  # 可选依赖，有则用它（更准）
        data = yaml.safe_load(text) or {}
        proxies = data.get("proxies") or []
        return [_node(p, source) for p in proxies if isinstance(p, dict) and p.get("server")]
    except Exception:
        pass
    nodes, in_proxies = [], False
    for line in text.splitlines():
        if re.match(r"^proxies\s*:", line):
            in_proxies = True; continue
        if in_proxies and re.match(r"^[A-Za-z_-]+\s*:", line):
            break
        if not in_proxies:
            continue
        s = line.strip()
        if s.startswith("- {") or s.startswith("-{"):
            p = _parse_flow(s[1:].strip())
            if p.get("server"):
                nodes.append(_node(p, source))
        elif s.startswith("- name:"):
            nodes.append(_node({"name": _scalar(s.split(":", 1)[1])}, source))
        elif nodes and ":" in s and not s.startswith("-"):
            k, v = s.split(":", 1)
            if k.strip() in ("type", "server", "port", "uuid", "password", "cipher"):
                nodes[-1]["clash"][k.strip()] = _scalar(v)
                if k.strip() in ("type", "server", "port"):
                    nodes[-1][k.strip()] = _scalar(v)
    return [n for n in nodes if n.get("server")]

def _node(p: dict, source: str) -> dict:
    return {"name": str(p.get("name") or p.get("server") or "node"),
            "type": str(p.get("type") or "").lower(),
            "server": str(p.get("server") or ""),
            "port": int(p["port"]) if str(p.get("port", "")).isdigit() else p.get("port"),
            "source": source, "link": None, "clash": p, "latency_ms": None}

def parse_share_link(link: str, source: str) -> dict | None:
    link = html.unescape(link).rstrip(").,;")
    proto = link.split("://", 1)[0].lower()
    name = urllib.parse.unquote(link.split("#", 1)[1]) if "#" in link else ""
    server, port = "", None
    try:
        if proto == "vmess":
            raw = link[8:].split("#")[0]
            raw += "=" * (-len(raw) % 4)
            cfg = json.loads(base64.b64decode(raw))
            server, port, name = cfg.get("add", ""), cfg.get("port"), name or cfg.get("ps", "")
        else:
            u = urllib.parse.urlparse(link)
            server, port = u.hostname or "", u.port
    except Exception:
        return None
    if not server:
        return None
    return {"name": name or server, "type": proto, "server": server, "port": port,
            "source": source, "link": link, "clash": None, "latency_ms": None}

def parse_telegram(text: str, source: str) -> list[dict]:
    out = []
    for link in LINK_RE.findall(html.unescape(text)):
        n = parse_share_link(link, source)
        if n:
            out.append(n)
    return out

# ---------- 抓取 ----------
def _fetch_one(item: tuple[str, str, str], timeout: float):
    name, kind, url = item
    try:
        text = _get(url, timeout)
        nodes = parse_clash_yaml(text, name) if kind == "clash" else parse_telegram(text, name)
        return name, url, nodes, None
    except Exception as e:  # 单源失败不影响其他源
        return name, url, [], f"{type(e).__name__}: {e}"

def fetch_all(timeout: float = 20, max_workers: int = 8,
              sources: list[tuple[str, str, str]] | None = None) -> tuple[list[dict], list[dict]]:
    """并发抓全部来源并去重。返回 (节点列表, 每源报告)。

    源列表默认走远程配置（load_sources），换源不用换代码。
    """
    if sources is None:
        sources = load_sources()
    report, all_nodes, seen_fastsocks = [], [], False
    with cf.ThreadPoolExecutor(max_workers=max_workers) as ex:
        for name, url, nodes, err in ex.map(lambda s: _fetch_one(s, timeout), sources):
            if name.startswith("fastsocks"):
                if seen_fastsocks and nodes:
                    continue  # 当日已成功就不用昨日的
                if nodes:
                    seen_fastsocks = True
            report.append({"source": name, "url": url, "count": len(nodes), "error": err})
            all_nodes += nodes
    seen, deduped = set(), []
    for n in all_nodes:
        cred = ""
        if n.get("clash"):
            cred = str(n["clash"].get("uuid") or n["clash"].get("password") or "")
        key = (n["type"], n["server"], str(n["port"]), cred) if cred else \
              (n["link"].split("#")[0] if n.get("link") else (n["type"], n["server"], str(n["port"]), n["name"]))
        if key not in seen:
            seen.add(key); deduped.append(n)
    return deduped, report

# ---------- 测延迟（TCP 连接耗时，仅供排序参考） ----------
def _tcp_ms(server: str, port, timeout: float = 3) -> float | None:
    try:
        t0 = time.perf_counter()
        with socket.create_connection((server, int(port)), timeout=timeout):
            return round((time.perf_counter() - t0) * 1000)
    except Exception:
        return None

def test_latency(nodes: list[dict], limit: int = 200, max_workers: int = 50) -> list[dict]:
    """测前 limit 个节点延迟，能连的排前面（延迟升序），其余保持原序跟在后面。"""
    head, tail = nodes[:limit], nodes[limit:]
    with cf.ThreadPoolExecutor(max_workers=max_workers) as ex:
        for n, ms in zip(head, ex.map(lambda n: _tcp_ms(n["server"], n["port"]), head)):
            n["latency_ms"] = ms
    ok = sorted([n for n in head if n["latency_ms"] is not None], key=lambda n: n["latency_ms"])
    return ok + [n for n in head if n["latency_ms"] is None] + tail

def fetch_low_latency(max_ms: float = 400, test_limit: int | None = None,
                      max_workers: int = 50) -> tuple[list[dict], list[dict]]:
    """一键拉最新 + 本地测延迟，只留 ≤max_ms 的低延迟节点（高延迟/不可用/未测全剔除）。

    test_limit=None 表示全部测；节点多时可传 500 只测前 500 个。
    返回 (低延迟节点[延迟升序], 每源抓取报告)。
    """
    nodes, report = fetch_all()
    limit = len(nodes) if test_limit is None else test_limit
    nodes = test_latency(nodes, limit=limit, max_workers=max_workers)
    kept = [n for n in nodes
            if n.get("latency_ms") is not None and n["latency_ms"] <= max_ms]
    return kept, report

def start_auto_refresh(callback, interval_minutes: float = 30,
                       max_ms: float = 400, run_now: bool = True) -> threading.Event:
    """后台每 interval_minutes 分钟自动拉最新低延迟节点，调 callback(nodes, report)。

    exe 启动时调用一次即可；返回的 Event .set() 可停止。callback 里更新 UI
    时注意切回主线程（如 Tkinter 用 widget.after，PyQt 用信号）。
    """
    stop = threading.Event()
    def _loop():
        first = True
        while not stop.is_set():
            if run_now or not first:
                try:
                    nodes, report = fetch_low_latency(max_ms=max_ms)
                    callback(nodes, report)
                except Exception:
                    pass  # 本轮失败等下一轮，不打断工具箱
            first = False
            stop.wait(interval_minutes * 60)
    threading.Thread(target=_loop, daemon=True, name="free-nodes-refresh").start()
    return stop

# ---------- 导出 ----------
def export_share_links(nodes: list[dict]) -> str:
    """导出分享链接文本（每行一条），可再 Base64 成 V2Ray 订阅。"""
    return "\n".join(n["link"] for n in nodes if n.get("link"))

def export_clash_yaml(nodes: list[dict]) -> str:
    """导出 Clash/Mihomo 配置（仅含带 clash 原始配置的节点）。"""
    lines = ["proxies:"]
    for n in nodes:
        if not n.get("clash"):
            continue
        items = ", ".join(f"{k}: {json.dumps(v, ensure_ascii=False)}"
                          for k, v in n["clash"].items()
                          if isinstance(v, (str, int, float, bool)))
        lines.append(f"  - {{{items}}}")
    return "\n".join(lines) + "\n"

def save_cache(nodes: list[dict], path: str = "nodes_cache.json") -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"), "nodes": nodes},
                  f, ensure_ascii=False)

if __name__ == "__main__":
    import sys
    nodes, report = fetch_all()
    for r in report:
        print(f"{r['source']:22s} {r['count']:5d} 条  {r['error'] or ''}")
    print(f"去重后共 {len(nodes)} 个节点")
    if "--latency" in sys.argv:
        n = int(sys.argv[sys.argv.index("--latency") + 1])
        nodes = test_latency(nodes, limit=n)
        for node in nodes[:10]:
            print(node["latency_ms"], "ms", node["type"], node["name"][:40])
