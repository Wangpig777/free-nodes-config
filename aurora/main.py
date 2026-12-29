#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AURORA · 极光代理 —— 原创 UI 的 Python 桌面代理客户端外壳
设计语言：深空底色 + 极光渐变光晕 + 毛玻璃卡片 + 中央连接光球
（不照搬任何现有客户端的布局）

功能：
  - 一键获取节点：调用同目录 free_nodes.fetch_all() 抓 7 个源去重
  - 自动测延迟：free_nodes.test_latency()，默认只保留 <=400ms 低延迟
  - 节点卡片墙：搜索 / 协议筛选 / 延迟颜色徽标 / 点击选中 / 复制链接
  - 导出 Clash YAML / 分享链接；系统代理开关（Windows 注册表，真实生效）
  - 连接内核：留 on_connect(node) / on_disconnect() 钩子，接你的 sing-box/Xray

运行：pip install PySide6 && python main.py
打包 exe：pyinstaller --noconfirm --windowed --onefile --name Aurora main.py
"""
from __future__ import annotations

import json
import math
import os
import sys
import time

from PySide6.QtCore import (Qt, QThread, QTimer, Signal, QPointF, QRectF,
                           QEasingCurve, QPropertyAnimation)
from PySide6.QtGui import (QColor, QPixmap, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient, QBrush)
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMainWindow, QPushButton,
                               QGraphicsDropShadowEffect, QScrollArea, QSizePolicy, QStackedWidget,
                               QFileDialog, QGraphicsOpacityEffect, QSlider, QTextEdit, QVBoxLayout, QWidget)

try:
    import free_nodes
except Exception:  # 没带模块也能看 UI
    free_nodes = None

# ---------------- 设计令牌 ----------------
BG = "#000000"
CARD = "rgba(255,255,255,0.045)"
CARD_BORDER = "rgba(255,255,255,0.14)"
TEXT = "#F2EFE8"
MUTED = "#A8A39A"
TEAL, VIOLET, PINK, SKY = "#FFFFFF", "#D4D4D4", "#A3A3A3", "#E5E5E5"  # 黑白主题：强调色全白
GRAD = f"qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {TEAL},stop:0.55 {SKY},stop:1 {VIOLET})"
FONT = "Inter"  # SkillManager 字体栈 Inter/PingFang SC/Microsoft YaHei，Qt 自动回退中文
FONT_FALLBACKS = ["PingFang SC", "Microsoft YaHei", "Microsoft YaHei UI"]

# ---- 外观（参考 SkillManager 设置·外观 ThemePicker）----
COLOR_PRESETS = [("indigo","靛紫","#5b5bf5"),("green","护眼绿","#059669"),("morandi","莫兰迪","#7c7c8a"),
    ("midnight","午夜蓝","#2f54eb"),("rose","玫瑰红","#e11d48"),("amber","琥珀金","#d97706"),
    ("teal","青碧","#0d9488"),("violet","紫罗兰","#7c3aed"),("sky","天蓝","#0284c7"),("slate","墨石","#475569")]
GRADIENT_PRESETS = [("grad-star","星夜","#6d5dfc","#4f46e5","#a855f7"),("grad-sunset","落日","#f4572e","#f97316","#e11d48"),
    ("grad-aurora","极光","#0891b2","#06b6d4","#8b5cf6"),("grad-rose","玫瑰","#e11d48","#f43f5e","#a855f7"),
    ("grad-forest","森林","#059669","#10b981","#3b82f6"),("grad-gold","鎏金","#d97706","#f59e0b","#ef4444"),
    ("grad-ocean","深海","#2563eb","#3b82f6","#14b8a6"),("grad-grape","葡萄","#8b5cf6","#a855f7","#ec4899"),
    ("grad-flame","焰火","#ef4444","#ef4444","#f59e0b"),("grad-graphite","石墨","#64748b","#64748b","#2563eb")]
ACCENT_PRESETS = ["#5b5bf5","#ef4444","#f59e0b","#22c55e","#3b82f6","#8b5cf6","#ec4899","#0ea5e9"]
APPEARANCE = {"mode":"dark","preset":None,"accent":None,"glass":1.0,
              "wallpaper":None,"veil":0.35,"blur":False,"immersive":True,"winter":False,"fluid_opacity":0.44}
LIGHT_MODE = False
CARD_WIDGETS = []

def accent_color():
    if APPEARANCE["accent"]:
        return APPEARANCE["accent"]
    for pid, _n, c, *_ in COLOR_PRESETS + GRADIENT_PRESETS:
        if pid == APPEARANCE["preset"]:
            return c
    return "#FFFFFF"

def _settings_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "aurora-settings.json")

def load_appearance():
    global LIGHT_MODE, TEXT, MUTED
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            APPEARANCE.update(json.load(f))
    except Exception:
        pass
    LIGHT_MODE = APPEARANCE["mode"] == "light"
    if LIGHT_MODE:
        TEXT, MUTED = "#26231d", "#8d877d"

def save_appearance():
    try:
        with open(_settings_path(), "w", encoding="utf-8") as f:
            json.dump(APPEARANCE, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


DEMO_NODES = [
    {"name": "🇯🇵 东京 · 极速 01", "type": "hysteria2", "server": "jp1.example.net", "port": 443, "source": "示例", "link": None, "clash": None, "latency_ms": 68},
    {"name": "🇸🇬 新加坡 · 极速 02", "type": "vless", "server": "sg2.example.net", "port": 443, "source": "示例", "link": None, "clash": None, "latency_ms": 92},
    {"name": "🇭🇰 香港 · 低延迟 03", "type": "trojan", "server": "hk3.example.net", "port": 8443, "source": "示例", "link": None, "clash": None, "latency_ms": 118},
    {"name": "🇺🇸 洛杉矶 · 04", "type": "vmess", "server": "us4.example.net", "port": 443, "source": "示例", "link": None, "clash": None, "latency_ms": 156},
    {"name": "🇰🇷 首尔 · 05", "type": "shadowsocks", "server": "kr5.example.net", "port": 8388, "source": "示例", "link": None, "clash": None, "latency_ms": 187},
    {"name": "🇹🇼 台北 · 06", "type": "vless", "server": "tw6.example.net", "port": 443, "source": "示例", "link": None, "clash": None, "latency_ms": 214},
    {"name": "🇩🇪 法兰克福 · 07", "type": "trojan", "server": "de7.example.net", "port": 443, "source": "示例", "link": None, "clash": None, "latency_ms": 268},
    {"name": "🇬🇧 伦敦 · 08", "type": "hysteria2", "server": "uk8.example.net", "port": 443, "source": "示例", "link": None, "clash": None, "latency_ms": 331},
    {"name": "🇦🇺 悉尼 · 09", "type": "vmess", "server": "au9.example.net", "port": 443, "source": "示例", "link": None, "clash": None, "latency_ms": 389},
]


def latency_style(ms):
    if ms is None:
        return "#404040", "未测"
    if ms < 150:
        return "#FFFFFF", f"{ms} ms"
    if ms <= 400:
        return "#D4D4D4", f"{ms} ms"
    if ms <= 800:
        return "#8A8A8A", f"{ms} ms"
    return "#525252", f"{ms} ms"


# ---------------- 自定义绘制：极光背景 ----------------
class AuroraBackground(QWidget):
    """背景层：纯黑（默认）/ 主题配色渐变 / 应用壁纸（蒙版+模糊），参考 SkillManager。"""
    _pixmap = None
    _pixmap_path = None
    _scaled_cache = {}  # (path,w,h,blur) -> 已缩放壁纸，避免每帧重缩放

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        base = QColor("#eceff6" if LIGHT_MODE else "#000000")
        p.fillRect(self.rect(), base)
        w, h = self.width(), self.height()
        # 主题配色渐变光晕
        preset = APPEARANCE["preset"]
        cols = None
        for pid, _n, c, *rest in COLOR_PRESETS + GRADIENT_PRESETS:
            if pid == preset:
                cols = [c] + list(rest)
        if cols:
            blobs = [(0.12,0.02,0.62,cols[0],52),(0.92,0.08,0.58,cols[-1],44),
                     (0.55,1.05,0.62,cols[0],36),(0.15,0.95,0.5,cols[-1],30)]
            for xr, yr, rr, col, alpha in blobs:
                c = QColor(col); c.setAlpha(alpha if not LIGHT_MODE else alpha // 2)
                g = QRadialGradient(QPointF(w*xr, h*yr), max(w,h)*rr)
                g.setColorAt(0, c)
                c2 = QColor(col); c2.setAlpha(0); g.setColorAt(1, c2)
                p.fillRect(self.rect(), QBrush(g))
        # 应用壁纸
        wp = (os.path.join(os.path.dirname(os.path.abspath(__file__)), "winter.jpg")
              if APPEARANCE.get("winter") else APPEARANCE["wallpaper"])
        if wp and os.path.exists(wp):
            if AuroraBackground._pixmap_path != wp:
                AuroraBackground._pixmap = QPixmap(wp)
                AuroraBackground._pixmap_path = wp
            pix = AuroraBackground._pixmap
            if pix and not pix.isNull():
                key = (wp, w, h, bool(APPEARANCE["blur"]))
                scaled = AuroraBackground._scaled_cache.get(key)
                if scaled is None:
                    scaled = pix.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                    if APPEARANCE["blur"]:
                        small = scaled.scaled(max(2,w//24), max(2,h//24), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                        scaled = small.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                    AuroraBackground._scaled_cache = {key: scaled}
                p.drawPixmap((w-scaled.width())//2, (h-scaled.height())//2, scaled)
                veil = QColor("#eceff6" if LIGHT_MODE else "#000000")
                veil.setAlpha(int(APPEARANCE["veil"] * 255))
                p.fillRect(self.rect(), veil)
        p.end()


# ---------------- 自定义绘制：连接光球 ----------------
class ConnectOrb(QWidget):
    """潮汐进度连接按钮（DawnUI tide-progress 思路，黑白流体玻璃）：
    点连接液面起伏涨满，断开退潮；涨潮中显示百分比，满潮显示电源符号。"""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedSize(190, 190)
        self.setCursor(Qt.PointingHandCursor)
        self.connected = False
        self.level = 0.10        # 当前液面 0..1
        self.phase = 0.0         # 波浪相位
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(30)

    def _target(self):
        return 0.97 if self.connected else 0.10

    def _tick(self):
        self.phase = (self.phase + 0.09) % (math.pi * 2)
        target = self._target()
        if abs(self.level - target) > 0.002:
            # 涨潮/退潮：先快后慢，到位吸附（修百分比卡在 85% 的 bug）
            self.level += (target - self.level) * 0.09
            if abs(self.level - target) <= 0.01:
                self.level = target
            self.update()
        elif self.connected:
            self.update()  # 已连接保持波浪呼吸

    def mousePressEvent(self, _):
        self.clicked.emit()

    def _wave_path(self, cx, cy, r, level, phase, amp):
        """液面波浪路径：正弦起伏的液面 + 圆底。"""
        top = cy - r
        surface_y = top + (1 - level) * r * 2
        path = QPainterPath()
        path.moveTo(cx - r, surface_y)
        steps = 48
        for i in range(steps + 1):
            x = cx - r + (2 * r) * i / steps
            y = surface_y + math.sin(phase + i / steps * math.pi * 2.2) * amp
            path.lineTo(x, y)
        path.lineTo(cx + r, cy + r)
        path.lineTo(cx - r, cy + r)
        path.closeSubpath()
        return path

    def paintEvent(self, _):
        p = QPainter(self)
        p.setOpacity(APPEARANCE.get("fluid_opacity", 0.44))  # 连接按钮透明度 44%
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        pulse = (math.sin(self.phase * 0.5) + 1) / 2
        # 外圈光晕（呼吸，满潮更亮）
        for i, (r, a) in enumerate([(88, 8), (77, 14), (67, 22)]):
            rr = r + pulse * (6 - i * 2)
            c = QColor("white")
            c.setAlpha(int(a * (0.35 + self.level * 0.65) * (0.6 + pulse * 0.4)))
            p.setPen(Qt.NoPen); p.setBrush(c)
            p.drawEllipse(QPointF(cx, cy), rr, rr)
        # 旋转弧线
        rect = QRectF(cx - 63, cy - 63, 126, 126)
        pen = QPen(QColor(255, 255, 255, int(90 + self.level * 165)), 3)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen); p.setBrush(Qt.NoBrush)
        start = int(math.degrees(self.phase * 0.6) * 16)
        p.drawArc(rect, start, 150 * 16)
        p.drawArc(rect, start + 180 * 16, 90 * 16)
        # 玻璃球底（黑玻璃渐变）
        r = 55
        g = QRadialGradient(QPointF(cx - 20, cy - 26), 105)
        g.setColorAt(0, QColor("#3A3A3A")); g.setColorAt(0.55, QColor("#161616")); g.setColorAt(1, QColor("#000000"))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), r, r)
        # 潮汐液面（双层波：后层灰、前层白渐变），裁剪在球内
        p.save()
        clip = QPainterPath(); clip.addEllipse(QPointF(cx, cy), r, r)
        p.setClipPath(clip)
        amp = 3.2 + (1 - abs(self.level - 0.5) * 2) * 2.4  # 中段波浪最大
        back = self._wave_path(cx, cy, r, min(1.0, self.level + 0.025), self.phase + 1.7, amp * 0.8)
        p.setBrush(QColor(140, 140, 140, 150)); p.setPen(Qt.NoPen)
        p.drawPath(back)
        front = self._wave_path(cx, cy, r, self.level, self.phase, amp)
        lg = QLinearGradient(cx, cy - r, cx, cy + r)
        lg.setColorAt(0, QColor(255,255,255,225)); lg.setColorAt(0.55, QColor(220,220,220,205)); lg.setColorAt(1, QColor(160,160,160,190))
        p.setBrush(QBrush(lg))
        p.drawPath(front)
        # 液面高光线
        p.setPen(QPen(QColor(255, 255, 255, 200), 1.6))
        surface_y = cy - r + (1 - self.level) * r * 2
        hl = QPainterPath()
        for i in range(49):
            x = cx - r + 2 * r * i / 48
            y = surface_y + math.sin(self.phase + i / 48 * math.pi * 2.2) * amp
            hl.moveTo(x, y) if i == 0 else hl.lineTo(x, y)
        p.setBrush(Qt.NoBrush)
        p.drawPath(hl)
        p.restore()
        # 玻璃边缘 + 镜面高光
        p.setPen(QPen(QColor(255, 255, 255, 130), 1.4)); p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), r, r)
        spec = QRadialGradient(QPointF(cx - 24, cy - 34), 42)
        spec.setColorAt(0, QColor(255, 255, 255, 55)); spec.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(spec))
        p.drawEllipse(QPointF(cx - 24, cy - 34), 30, 18)
        # 中央：涨潮中显示百分比，稳定后电源符号
        moving = abs(self.level - self._target()) > 0.012
        if moving:
            pct = int(round(max(0.0, min(1.0, (self.level - 0.10) / 0.87)) * 100))
            p.setFont(make_font(21, 600))
            p.setPen(QColor("black" if self.level > 0.42 else "white"))
            p.drawText(QRectF(cx - 45, cy - 16, 90, 32), Qt.AlignCenter, f"{pct}%")
        else:
            p.setPen(QPen(QColor("black" if self.connected else "white"), 5, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(cx - 20, cy - 16, 40, 40), 55 * 16, 250 * 16)
            p.drawLine(QPointF(cx, cy - 26), QPointF(cx, cy - 4))
        p.end()


# ---------------- 后台抓取线程 ----------------
class FetchWorker(QThread):
    done = Signal(list, list)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, test_limit=300):
        super().__init__()
        self.test_limit = test_limit

    def run(self):
        if free_nodes is None:
            self.failed.emit("未找到 free_nodes.py，请把它放在 main.py 同目录")
            return
        try:
            self.progress.emit("正在并发抓取 7 个节点源…")
            nodes, report = free_nodes.fetch_all()
            self.progress.emit(f"去重后 {len(nodes)} 个节点，正在测延迟（前 {self.test_limit} 个）…")
            nodes = free_nodes.test_latency(nodes, limit=self.test_limit)
            self.done.emit(nodes, report)
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


# ---------------- 小组件工厂 ----------------
def make_font(size, weight=400):
    f = QFont(FONT, size)
    f.setFamilies([FONT] + FONT_FALLBACKS)
    f.setWeight(QFont.Weight(weight))
    return f

def label(text, size=13, color=TEXT, bold=False, weight=None):
    lb = QLabel(text)
    lb.setFont(make_font(size, weight if weight else (600 if bold else 400)))
    lb.setStyleSheet(f"color:{color};background:transparent;")
    lb.setWordWrap(True)
    return lb


def card_style():
    dim = APPEARANCE["glass"] * (0.55 if APPEARANCE["immersive"] and APPEARANCE["wallpaper"] else 1.0)
    if LIGHT_MODE:
        return ("QFrame#glassCard{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                f"stop:0 rgba(255,255,255,{0.78*dim:.3f}),stop:1 rgba(255,255,255,{0.62*dim:.3f}));"
                "border:1px solid rgba(255,255,255,0.55);border-radius:12px;}")
    return ("QFrame#glassCard{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            f"stop:0 rgba(255,255,255,{0.075*dim:.3f}),stop:0.45 rgba(255,255,255,{0.04*dim:.3f}),"
            f"stop:1 rgba(255,255,255,{0.02*dim:.3f}));"
            "border:1px solid rgba(255,255,255,0.12);border-radius:12px;}")

def card():
    f = QFrame()
    f.setObjectName("glassCard")
    CARD_WIDGETS.append(f)
    f.setStyleSheet(card_style())
    return f


class GlassButton(QPushButton):
    """液态玻璃按钮（交互思路参考 LeiBox liquid-glass-button / action-button，
    Qt 原生重绘实现）：悬停弹性膨胀+光泽跟随指针，按下回弹收缩，
    加载时三点呼吸。variant: primary / ghost / chip。"""

    def __init__(self, text, variant="ghost", size=11, active=False):
        super().__init__(text)
        self.variant, self.active, self.loading = variant, active, False
        self.hover, self.press, self.shine_x, self.dot_phase = 0.0, 0.0, 0.5, 0.0
        self.ripples = []  # [x, y, 半径比例, 透明度]
        self.sweep = -0.4  # 流光扫过相位（主按钮）
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.setFont(make_font(size, 600 if variant == "primary" or active else 500))
        self.setStyleSheet("QPushButton{background:transparent;border:none;}")
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(16)

    def sizeHint(self):
        fm = self.fontMetrics()
        pad_x, pad_y = (44, 24) if self.variant == "primary" else (32, 16)
        from PySide6.QtCore import QSize
        return QSize(fm.horizontalAdvance(self.text()) + pad_x, fm.height() + pad_y)

    def set_active(self, active):
        self.active = active
        self.setFont(make_font(self.font().pointSize(), 600 if active else 500))
        self.update()

    def set_loading(self, loading, text=None):
        self.loading = loading
        if text:
            self.setText(text)
        self.setEnabled(not loading)
        self.update()

    def enterEvent(self, e):
        self._hover_target = 1.0
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover_target = 0.0
        super().leaveEvent(e)

    def mouseMoveEvent(self, e):
        self.shine_x = max(0.0, min(1.0, e.position().x() / max(1, self.width())))
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        self._press_target = 1.0
        # 点击涟漪（DawnUI ripple-pad 思路）
        self.ripples.append([e.position().x(), e.position().y(), 0.0, 0.55])
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._press_target = 0.0
        super().mouseReleaseEvent(e)

    _hover_target = 0.0
    _press_target = 0.0

    def _animate(self):
        changed = False
        for attr, target, speed in (("hover", self._hover_target, 0.22), ("press", self._press_target, 0.35)):
            cur = getattr(self, attr)
            nxt = cur + (target - cur) * speed
            if abs(nxt - cur) > 0.002:
                setattr(self, attr, nxt); changed = True
        if self.loading:
            self.dot_phase = (self.dot_phase + 0.08) % (math.pi * 2)
            changed = True
        if self.ripples:
            for r in self.ripples:
                r[2] += 0.09; r[3] *= 0.90
            self.ripples = [r for r in self.ripples if r[3] > 0.02 and r[2] < 1.6]
            changed = True
        if self.variant == "primary" and not self.loading:
            # 流体金属流光：周期性扫过（LeiBox liquid-metal 思路）
            self.sweep += 0.012
            if self.sweep > 1.5:
                self.sweep = -0.5
            changed = True
        if changed:
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # 悬停膨胀、按下收缩（弹性感来自缓动插值）
        grow = -self.press * 1.0  # 扁平：悬停不膨胀，按压微沉
        lift = -self.hover * 1.0 + self.press * 1.5
        mag_x = 0.0  # 扁平：去掉磁吸偏移
        rect = QRectF(2 - grow + mag_x, 2 - grow * 0.6 + lift, self.width() - 4 + grow * 2, self.height() - 4 + grow * 1.2)
        radius = 8.0 if self.variant == "nav" else min(17.0, rect.height() / 2)
        is_grad = self.variant == "primary" or (self.active and self.variant != "nav")
        if self.variant == "nav":
            fill = 30 if self.active else int(self.hover * 20)
            fc = QColor(accent_color()) if self.active and accent_color() != "#FFFFFF" else QColor(255,255,255)
            fc.setAlpha(fill + (26 if fc != QColor(255,255,255) else 0))
            p.setBrush(fc); p.setPen(Qt.NoPen)
        elif not self.isEnabled() and not self.loading:
            p.setBrush(QColor(255, 255, 255, 28)); p.setPen(Qt.NoPen)
        elif is_grad:
            g = QLinearGradient(rect.topLeft(), rect.bottomRight())
            ac = QColor(accent_color())
            if accent_color() == "#FFFFFF":
                g.setColorAt(0, QColor(255,255,255,215)); g.setColorAt(0.5, QColor(235,235,235,195)); g.setColorAt(1, QColor(200,200,200,180))
            else:
                g.setColorAt(0, ac.lighter(118)); g.setColorAt(0.5, ac); g.setColorAt(1, ac.darker(112))
            p.setBrush(QBrush(g))
            p.setPen(QPen(QColor(255, 255, 255, int(120 + self.hover * 135)), 1.2))
        else:
            alpha = int(10 + self.hover * 20)
            gg = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gg.setColorAt(0, QColor(255, 255, 255, alpha + 14))
            gg.setColorAt(0.5, QColor(255, 255, 255, alpha))
            gg.setColorAt(1, QColor(0, 0, 0, 40))
            p.setBrush(QBrush(gg))
            p.setPen(QPen(QColor(255, 255, 255, int(36 + self.hover * 90)), 1.1))
        # 悬停外发光
        if self.hover > 0.03:
            glow = QColor("#FFFFFF")
            glow.setAlpha(int(self.hover * 16))
            p.setPen(QPen(glow, 3)); p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), radius + 2, radius + 2)
            p.setPen(QPen(QColor(255, 255, 255, int(70 + self.hover * 130)), 1.2))
            if is_grad:
                g = QLinearGradient(rect.topLeft(), rect.bottomRight())
                ac = QColor(accent_color())
                if accent_color() == "#FFFFFF":
                    g.setColorAt(0, QColor(255,255,255,215)); g.setColorAt(0.5, QColor(235,235,235,195)); g.setColorAt(1, QColor(200,200,200,180))
                else:
                    g.setColorAt(0, ac.lighter(118)); g.setColorAt(0.5, ac); g.setColorAt(1, ac.darker(112))
                p.setBrush(QBrush(g))
            elif self.variant == "nav":
                fc = QColor(accent_color()) if self.active and accent_color() != "#FFFFFF" else QColor(255,255,255)
                fc.setAlpha(30 if self.active else int(self.hover * 20))
                p.setBrush(fc)
            else:
                p.setBrush(QColor(255, 255, 255, int(10 + self.hover * 20)))
        p.drawRoundedRect(rect, radius, radius)
        # 顶部玻璃高光
        hi = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.center().y()))
        hi.setColorAt(0, QColor(255, 255, 255, 0 if self.variant == 'nav' else int(18 + self.hover * 26)))
        hi.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(hi))
        p.drawRoundedRect(rect.adjusted(1, 1, -1, -rect.height() * 0.45), radius, radius)
        # 流体玻璃：液滴高光（椭圆光斑随指针流动）+ 边缘折射（nav 平面行跳过）
        p.save()
        clip = QPainterPath(); clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)
        if self.variant == 'nav':
            p.setClipRect(QRectF(0,0,0,0))  # nav 不画玻璃层
        blob_x = rect.left() + rect.width() * (0.5 + (self.shine_x - 0.5) * (0.4 + self.hover * 0.6))
        blob = QRadialGradient(QPointF(blob_x, rect.top() + rect.height() * 0.18), rect.width() * 0.55)
        blob.setColorAt(0, QColor(255, 255, 255, int(22 + self.hover * 42)))
        blob.setColorAt(0.55, QColor(255, 255, 255, int(6 + self.hover * 12)))
        blob.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(blob))
        p.drawEllipse(QPointF(blob_x, rect.top() + rect.height() * 0.10),
                      rect.width() * 0.52, rect.height() * 0.85)
        # 底部折射暗边 + 顶部亮边，玻璃厚度感
        p.setBrush(QColor(0, 0, 0, 16 if is_grad else 26))
        p.drawRoundedRect(rect.adjusted(1, rect.height() * 0.62, -1, -1), radius, radius)
        p.setPen(QPen(QColor(255, 255, 255, int(46 + self.hover * 60)), 1.0))
        p.drawLine(QPointF(rect.left() + radius, rect.top() + 1.2),
                   QPointF(rect.right() - radius, rect.top() + 1.2))
        p.restore()
        # 光泽跟随指针
        if self.hover > 0.03:
            sx = rect.left() + rect.width() * self.shine_x
            shine = QRadialGradient(QPointF(sx, rect.center().y()), rect.width() * 0.45)
            shine.setColorAt(0, QColor(255, 255, 255, int(self.hover * 30)))
            shine.setColorAt(1, QColor(255, 255, 255, 0))
            p.setBrush(QBrush(shine))
            p.drawRoundedRect(rect, radius, radius)
        # 流光扫过（主按钮）
        if self.variant == "primary" and -0.4 < self.sweep < 1.4:
            sx = rect.left() + rect.width() * self.sweep
            sweep_g = QLinearGradient(sx - 46, rect.top(), sx + 46, rect.bottom())
            sweep_g.setColorAt(0, QColor(255, 255, 255, 0))
            sweep_g.setColorAt(0.5, QColor(255, 255, 255, 42))
            sweep_g.setColorAt(1, QColor(255, 255, 255, 0))
            p.save()
            clip = QPainterPath(); clip.addRoundedRect(rect, radius, radius)
            p.setClipPath(clip)
            p.setPen(Qt.NoPen); p.setBrush(QBrush(sweep_g))
            p.drawRect(rect)
            p.restore()
        # 点击涟漪
        for rx, ry, rr, ra in self.ripples:
            p.save()
            clip = QPainterPath(); clip.addRoundedRect(rect, radius, radius)
            p.setClipPath(clip)
            c = QColor("black" if is_grad else "white")
            c.setAlpha(int(ra * 130))
            p.setPen(Qt.NoPen); p.setBrush(c)
            rad = rr * max(self.width(), self.height()) * 0.75
            p.drawEllipse(QPointF(rx, ry), rad, rad)
            p.restore()
        # 文字 / 加载三点
        p.setFont(self.font())
        p.setPen(QColor(accent_color()) if (self.variant == "nav" and self.active and accent_color() != "#FFFFFF")
                 else QColor("#26231d" if LIGHT_MODE else "#FFFFFF") if (self.variant == "nav" and self.active)
                 else QColor("#57524a" if LIGHT_MODE else "#CCC8BF") if self.variant == "nav"
                 else QColor("white") if (is_grad and accent_color() != "#FFFFFF")
                 else QColor("black") if is_grad else QColor("#26231d" if LIGHT_MODE else "#FFFFFF"))
        if self.loading:
            p.drawText(rect.adjusted(0, 0, -34, 0), Qt.AlignCenter, self.text())
            for i in range(3):
                a = (math.sin(self.dot_phase - i * 0.9) + 1) / 2
                c = QColor("black"); c.setAlpha(int(90 + a * 165))
                p.setBrush(c); p.setPen(Qt.NoPen)
                cx = rect.right() - 30 + i * 9
                p.drawEllipse(QPointF(cx, rect.center().y()), 2.4 + a * 1.1, 2.4 + a * 1.1)
        elif self.variant == "nav":
            p.drawText(rect.adjusted(14, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        else:
            p.drawText(rect, Qt.AlignCenter, self.text())
        p.end()


def chip(text, active=False):
    return GlassButton(text, variant="chip", size=11, active=active)


def gradient_button(text, size=13):
    return GlassButton(text, variant="primary", size=size)


def ghost_button(text):
    return GlassButton(text, variant="ghost", size=11)


class LatencyGauge(QWidget):
    """点状弧线延迟仪表（DawnUI budget-gauge 思路，黑白版）：
    圆点沿弧线点亮表示速度质量，数字滚动计数，带等级标签。"""

    def __init__(self):
        super().__init__()
        self.ms = None
        self.display = 0.0   # 滚动显示值
        self.lit = 0.0       # 点亮比例动画
        self.setFixedSize(250, 106)
        self.pulse = 0.0      # 特效脉冲 0..1，测延迟时扩散
        self.testing = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(16)

    def start_pulse(self):
        self.testing = True
        self.pulse = 0.0
        if not self._timer.isActive():
            self._timer.start(16)

    def stop_pulse(self):
        self.testing = False

    def set_ms(self, ms):
        self.ms = ms
        if not self._timer.isActive():
            self._timer.start(16)
        self.update()

    def _quality(self):
        if self.ms is None:
            return 0.0
        return max(0.04, min(1.0, 1.0 - self.ms / 650))

    def _animate(self):
        changed = False
        target = float(self.ms or 0)
        if abs(self.display - target) > 0.6:
            self.display += (target - self.display) * 0.28
            changed = True
        q = self._quality()
        if abs(self.lit - q) > 0.004:
            self.lit += (q - self.lit) * 0.18
            changed = True
        if self.testing:
            self.pulse = (self.pulse + 0.022) % 1.0
            changed = True
        if changed:
            self.update()
        elif self._timer.isActive():
            self._timer.stop()  # 静止停表，无感省电

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy, radius = self.width() / 2, self.height() * 0.86, 72
        # 特效：测延迟脉冲扩散环（三圈错相）
        if self.testing:
            for k in range(3):
                t = (self.pulse + k / 3) % 1.0
                rr = 26 + t * 62
                c = QColor(255, 255, 255, int((1 - t) * 130))
                p.setPen(QPen(c, 2.0 - t * 1.2)); p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, cy - 30), rr, rr * 0.72)
        total_dots = 41
        start, span = 210, 240  # 度，从左下扫到右下
        for i in range(total_dots):
            frac = i / (total_dots - 1)
            ang = math.radians(start - frac * span)
            x, y = cx + radius * math.cos(ang), cy - radius * math.sin(ang)
            on = frac <= self.lit
            if on:
                # 越靠前越亮，头部圆点放大
                head = max(0.0, 1.0 - abs(self.lit - frac) * 14)
                r = 3.2 + head * 2.6
                shade = int(110 + frac * 145)  # 黑白渐变点亮
                c = QColor(shade, shade, shade); c.setAlpha(int(170 + head * 85))
            else:
                r = 2.4
                c = QColor(255, 255, 255, 42)
            p.setPen(Qt.NoPen); p.setBrush(c)
            p.drawEllipse(QPointF(x, y), r, r)
        # 中央数字滚动计数
        p.setPen(QColor("white"))
        p.setFont(make_font(30, 600))
        txt = "--" if self.ms is None else f"{int(round(self.display))}"
        p.drawText(QRectF(0, cy - 54, self.width(), 42), Qt.AlignCenter, txt)
        p.setFont(make_font(11, 400))
        p.setPen(QColor(MUTED))
        if self.ms is None:
            grade = "未测速 · 点一键获取节点"
        elif self.ms < 120:
            grade = "ms · 极速 ⚡"
        elif self.ms <= 250:
            grade = "ms · 流畅"
        elif self.ms <= 400:
            grade = "ms · 一般"
        else:
            grade = "ms · 偏慢"
        p.drawText(QRectF(0, cy - 16, self.width(), 22), Qt.AlignCenter, grade)
        # 两端刻度
        p.setFont(make_font(9, 400))
        p.drawText(QRectF(cx - radius - 26, cy + 8, 52, 16), Qt.AlignCenter, "650")
        p.drawText(QRectF(cx + radius - 26, cy + 8, 52, 16), Qt.AlignCenter, "0 ms")
        p.end()





class FluidGlassCard(QFrame):
    """DawnUI glass-metrics 第四种 chrome 流体玻璃卡片（Qt 原生重绘）：
    a=#eef2f3 b=#6c7780 c=#11171d，speed≈2，intensity=1.6，pointer=0.86。
    深色烟雾在右侧流动，指针移动搅动玻璃中的色彩。"""
    def __init__(self, title):
        super().__init__()
        self.setObjectName("fluidCard")
        self.setStyleSheet("QFrame#fluidCard{background:transparent;border:none;}")
        self.setMouseTracking(True)
        self.phase = 0.0
        self.pointer = QPointF(0.85, 0.5)
        self.pointer_target = QPointF(0.85, 0.5)
        self.title_label = label(title, 11, "#3d454d")
        self.value_label = label("--", 24, "#11171d", bold=True)
        v = QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(6)
        v.addWidget(self.title_label); v.addWidget(self.value_label)
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick)
        self.timer.start(50)
        self.apply_opacity()

    def apply_opacity(self):
        eff = QGraphicsOpacityEffect(self)
        eff.setOpacity(APPEARANCE.get("fluid_opacity", 0.44))
        self.setGraphicsEffect(eff)

    def _tick(self):
        self.phase += 0.05 * 1.99
        self.pointer += (self.pointer_target - self.pointer) * 0.06
        self.update()

    def mouseMoveEvent(self, e):
        if self.width() and self.height():
            self.pointer_target = QPointF(e.position().x()/self.width(),
                                          e.position().y()/self.height())
        super().mouseMoveEvent(e)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath(); clip.addRoundedRect(rect, 14, 14)
        p.setClipPath(clip)
        w, h = rect.width(), rect.height()
        # 底：chrome 浅灰白，左侧最亮
        base = QLinearGradient(rect.topLeft(), rect.topRight())
        base.setColorAt(0, QColor("#eef2f3")); base.setColorAt(0.55, QColor("#cfd6da"))
        base.setColorAt(1, QColor("#8b959c"))
        p.fillRect(rect, QBrush(base))
        t = self.phase
        px, py = self.pointer.x(), self.pointer.y()
        # 流体烟雾团：深色 c 与中灰 b 交叠流动，指针搅动偏移
        blobs = [
            (0.88, 0.30, 0.62, "#11171d", 235, 1.0),
            (0.72, 0.78, 0.55, "#11171d", 200, 0.8),
            (1.02, 0.62, 0.50, "#2b3632", 190, 1.2),
            (0.62, 0.18, 0.42, "#6c7780", 165, 0.9),
            (0.80, 0.52, 0.38, "#075f68", 90, 1.1),
            (0.55, 0.88, 0.40, "#6c7780", 130, 0.7),
            (0.95, 0.05, 0.36, "#050706", 180, 1.3),
        ]
        for i, (xr, yr, rr, col, alpha, sp) in enumerate(blobs):
            dx = math.sin(t*sp + i*1.7) * 0.07 + (px-0.85)*0.16*sp
            dy = math.cos(t*sp*0.83 + i*2.3) * 0.12 + (py-0.5)*0.20*sp
            cx, cy = rect.left()+w*(xr+dx), rect.top()+h*(yr+dy)
            rad = max(w, h) * rr * (1 + 0.08*math.sin(t*sp + i))
            g = QRadialGradient(QPointF(cx, cy), rad)
            c0 = QColor(col); c0.setAlpha(alpha)
            c1 = QColor(col); c1.setAlpha(int(alpha*0.55))
            c2 = QColor(col); c2.setAlpha(0)
            g.setColorAt(0, c0); g.setColorAt(0.55, c1); g.setColorAt(1, c2)
            p.fillRect(rect, QBrush(g))
        # 玻璃高光：顶部斜射白光 + 左侧亮边
        hi = QLinearGradient(rect.topLeft(), rect.bottomRight())
        hi.setColorAt(0, QColor(255,255,255,90)); hi.setColorAt(0.4, QColor(255,255,255,0))
        p.fillRect(rect, QBrush(hi))
        p.setClipping(False)
        p.setPen(QPen(QColor(255,255,255,70), 1)); p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 14, 14)
        p.end()


class StarSpark(QPushButton):
    """DawnUI star-spark 星标闪耀：收藏时星星旋转到位，尖角迸出火花。"""
    def __init__(self):
        super().__init__()
        self.setFixedSize(30, 30)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("QPushButton{background:transparent;border:none;}")
        self.on = False
        self.spin = 0.0
        self.spark = 0.0
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick)
        self.clicked.connect(self._toggle)

    def _toggle(self):
        self.on = not self.on
        self.spin = 0.0
        self.spark = 1.0 if self.on else 0.0
        self.timer.start(16)

    def _tick(self):
        self.spin = min(1.0, self.spin + 0.07)
        self.spark = max(0.0, self.spark - 0.045)
        if self.spin >= 1.0 and self.spark <= 0:
            self.timer.stop()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width()/2, self.height()/2
        # 火花粒子
        if self.spark > 0:
            for i in range(8):
                ang = i * math.pi/4 + 0.4
                dist = (1-self.spark) * 13 + 6
                x, y = cx + math.cos(ang)*dist, cy + math.sin(ang)*dist
                c = QColor("#FFFFFF"); c.setAlpha(int(self.spark*230))
                p.setPen(Qt.NoPen); p.setBrush(c)
                r = 1.6 * self.spark + 0.4
                p.drawEllipse(QPointF(x, y), r, r)
        # 星星旋转弹入
        ease = 1 - (1-self.spin)**3
        scale = 0.6 + 0.4*ease if self.on else 1.0
        rot = (1-ease) * -140 if self.on else 0
        p.translate(cx, cy); p.rotate(rot); p.scale(scale, scale)
        path = QPainterPath()
        for i in range(10):
            ang = -math.pi/2 + i*math.pi/5
            rad = 9.5 if i % 2 == 0 else 4.2
            x, y = math.cos(ang)*rad, math.sin(ang)*rad
            path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
        path.closeSubpath()
        if self.on:
            p.setBrush(QColor("#FFFFFF")); p.setPen(QPen(QColor("#FFFFFF"), 1.4))
        else:
            p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(255,255,255,150), 1.4))
        p.drawPath(path)
        p.end()



class PresetSwatch(QPushButton):
    """主题配色色卡（SkillManager preset-swatch）：渐变预览 + 名称，选中描边。"""
    def __init__(self, pid, name, c1, c2=None):
        super().__init__()
        self.pid, self.name, self.c1, self.c2 = pid, name, c1, c2 or c1
        self.selected = False
        self.setFixedSize(74, 56)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("QPushButton{background:transparent;border:none;}")

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(2, 2, self.width()-4, 34)
        g = QLinearGradient(rect.topLeft(), rect.bottomRight())
        g.setColorAt(0, QColor(self.c1)); g.setColorAt(1, QColor(self.c2))
        p.setBrush(QBrush(g))
        p.setPen(QPen(QColor(accent_color() if self.selected else "#888888"),
                      2 if self.selected else 1))
        if not self.selected:
            pen = QPen(QColor(255,255,255,40) if not LIGHT_MODE else QColor(0,0,0,30), 1)
            p.setPen(pen)
        p.drawRoundedRect(rect, 8, 8)
        p.setFont(make_font(10, 600 if self.selected else 400))
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(0, 38, self.width(), 16), Qt.AlignCenter, self.name)
        p.end()



class StretchToggle(QWidget):
    """拉伸开关（交互参考 DawnUI stretch-toggle，Qt 原生重绘）：
    滑块移动中拉长、到位回弹，轨道颜色随状态渐变。"""
    toggled = Signal(bool)

    def __init__(self, label_text="系统代理"):
        super().__init__()
        self.label_text = label_text
        self.on = False
        self.pos = 0.0          # 0=关 1=开
        self.setFixedHeight(44)
        self.setCursor(Qt.PointingHandCursor)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(16)

    def set_on(self, on, animate=True):
        self.on = on
        if not animate:
            self.pos = 1.0 if on else 0.0
        self.update()

    def mousePressEvent(self, _):
        self.on = not self.on
        self.toggled.emit(self.on)

    def _animate(self):
        target = 1.0 if self.on else 0.0
        nxt = self.pos + (target - self.pos) * 0.22
        if abs(nxt - self.pos) > 0.002:
            self.pos = nxt
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # 玻璃底板
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        p.setBrush(QColor(255, 255, 255, 16))
        p.setPen(QPen(QColor(255, 255, 255, 34), 1))
        p.drawRoundedRect(rect, 14, 14)
        p.setFont(make_font(11, 400))
        p.setPen(QColor("#FFFFFF"))
        p.drawText(rect.adjusted(16, 0, -70, 0), Qt.AlignVCenter | Qt.AlignLeft,
                   f"{self.label_text}：{'开' if self.on else '关'}")
        # 轨道
        tw, th = 52, 28
        tx, ty = self.width() - tw - 14, (self.height() - th) / 2
        track = QRectF(tx, ty, tw, th)
        if self.pos > 0.02:
            g = QLinearGradient(track.topLeft(), track.bottomRight())
            ac = QColor(accent_color())
            if accent_color() == "#FFFFFF":
                g.setColorAt(0, QColor(255,255,255,215)); g.setColorAt(0.5, QColor(235,235,235,195)); g.setColorAt(1, QColor(200,200,200,180))
            else:
                g.setColorAt(0, ac.lighter(118)); g.setColorAt(0.5, ac); g.setColorAt(1, ac.darker(112))
            p.setBrush(QBrush(g)); p.setPen(Qt.NoPen)
            p.setOpacity(0.35 + self.pos * 0.65)
            p.drawRoundedRect(track, th / 2, th / 2)
            p.setOpacity(1.0)
        else:
            p.setBrush(QColor(255, 255, 255, 30)); p.setPen(Qt.NoPen)
            p.drawRoundedRect(track, th / 2, th / 2)
        # 滑块：移动中拉长（速度越快越长），到位回弹
        speed = abs((1.0 if self.on else 0.0) - self.pos)
        kw = 22 + speed * 26
        kx = tx + 3 + self.pos * (tw - 6 - 22) - (kw - 22) * self.pos
        knob = QRectF(kx, ty + 3, kw, th - 6)
        p.setBrush(QColor("white")); p.setPen(Qt.NoPen)
        p.drawRoundedRect(knob, (th - 6) / 2, (th - 6) / 2)
        p.end()




class LiquidPill(QPushButton):
    """LeiBox liquid-glass-button 思路的液态玻璃小按钮（延迟徽标）：
    折射亮边 + 镜面高光带流动 + 液滴光斑 + 按压微缩，点击单测该节点。"""
    def __init__(self, text, quality=1.0):
        super().__init__(text)
        self.quality = quality
        self.phase = 0.0
        self.hover = 0.0
        self.hover_target = 0.0
        self.press = 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.setFont(make_font(10, 600))
        self.setFixedHeight(24)
        self.setMinimumWidth(64)
        self.setStyleSheet("QPushButton{background:transparent;border:none;}")
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick)
        self.timer.start(33)

    def _tick(self):
        if self.hover_target > 0 or self.hover > 0.02:
            self.phase += 0.045
            self.hover += (self.hover_target - self.hover) * 0.18
            self.update()

    def enterEvent(self, e):
        self.hover_target = 1.0; super().enterEvent(e)

    def leaveEvent(self, e):
        self.hover_target = 0.0; super().leaveEvent(e)

    def mousePressEvent(self, e):
        self.press = 1.0; super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self.press = 0.0; super().mouseReleaseEvent(e)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1.5 + self.press, -1, -1.5 + self.press)
        radius = rect.height() / 2
        clip = QPainterPath(); clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)
        # 玻璃体：越快越白的液态渐变，半透明
        base_alpha = int(120 + self.quality * 110 + self.hover * 30)
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        g.setColorAt(0, QColor(255, 255, 255, min(255, base_alpha + 55)))
        g.setColorAt(0.45, QColor(240, 244, 246, base_alpha))
        g.setColorAt(1, QColor(190, 198, 204, int(base_alpha * 0.82)))
        p.fillRect(rect, QBrush(g))
        # 镜面高光带：斜向流光周期扫过
        sweep = (self.phase % 3.2) / 3.2
        sx = rect.left() - rect.width() * 0.4 + sweep * rect.width() * 1.8
        sg = QLinearGradient(QPointF(sx, rect.top()), QPointF(sx + 26, rect.bottom()))
        sg.setColorAt(0, QColor(255, 255, 255, 0))
        sg.setColorAt(0.5, QColor(255, 255, 255, int(70 + self.hover * 90)))
        sg.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(rect, QBrush(sg))
        # 顶部液滴高光椭圆
        hi = QRadialGradient(QPointF(rect.center().x(), rect.top() + 2), rect.width() * 0.5)
        hi.setColorAt(0, QColor(255, 255, 255, 150))
        hi.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(rect, QBrush(hi))
        # 底部折射暗边（玻璃厚度）
        bot = QLinearGradient(QPointF(rect.left(), rect.bottom() - 7), rect.bottomLeft())
        bot.setColorAt(0, QColor(17, 23, 29, 0))
        bot.setColorAt(1, QColor(17, 23, 29, 52))
        p.fillRect(rect, QBrush(bot))
        p.setClipping(False)
        # 折射描边：上亮下暗双线
        p.setPen(QPen(QColor(255, 255, 255, int(150 + self.hover * 90)), 1.1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, radius, radius)
        # 文字
        p.setFont(self.font())
        p.setPen(QColor("#11171d"))
        p.drawText(rect, Qt.AlignCenter, self.text())
        p.end()



class NodeCard(QFrame):
    """节点卡片（优化版）：流体玻璃底 + 指针光泽 + 点阵波浪动画 + 入场淡入。
    字体层级照 SkillManager：名称 14/600、元信息 11/400、来源 10/400。"""
    clicked = Signal(dict)
    _seq = 0

    def __init__(self, node, selected=False):
        super().__init__()
        self.node = node
        self.selected = selected
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.setStyleSheet("NodeCard{background:transparent;border:none;}")
        self.hover = 0.0
        self.hover_target = 0.0
        self.shine = QPointF(0.5, 0.0)
        NodeCard._seq += 1
        self.phase = NodeCard._seq * 0.9
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick)
        self.timer.start(40)
        # 入场淡入
        eff = QGraphicsOpacityEffect(self); eff.setOpacity(0.0)
        self.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", self)
        anim.setDuration(420); anim.setStartValue(0.0); anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(lambda: self.setGraphicsEffect(None))
        QTimer.singleShot((NodeCard._seq % 9) * 45, anim.start)
        self._entrance = anim

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 15, 18, 14)
        lay.setSpacing(7)
        top = QHBoxLayout(); top.setSpacing(6)
        name = label(node.get("name", "node")[:26], 14, TEXT, bold=True)
        color, txt = latency_style(node.get("latency_ms"))
        _ms = node.get("latency_ms")
        _q = 0.0 if _ms is None else max(0.08, min(1.0, 1.0 - _ms / 650))
        pill = LiquidPill(txt, quality=_q)
        pill.setToolTip("点击单测这个节点延迟")
        pill.clicked.connect(lambda: self._ping_self(pill))
        top.addWidget(name, 1)
        star = StarSpark()
        star.on = bool(node.get("favorite"))
        star.clicked.connect(lambda: node.__setitem__("favorite", star.on))
        top.addWidget(star)
        top.addWidget(pill)
        lay.addLayout(top)
        # 协议芯片 + 地址
        meta = QHBoxLayout(); meta.setSpacing(8)
        proto = QLabel(str(node.get("type", "")).upper() or "—")
        proto.setFont(make_font(9, 600))
        proto.setStyleSheet(
            "color:#F2EFE8;background:rgba(255,255,255,0.14);"
            "border:1px solid rgba(255,255,255,0.28);border-radius:7px;padding:2px 8px;")
        meta.addWidget(proto)
        addr = label(f"{node.get('server','')}:{node.get('port','')}", 11, MUTED)
        meta.addWidget(addr, 1)
        lay.addLayout(meta)
        # 延迟点阵：12 点波浪呼吸，点亮越多越快
        ms = node.get("latency_ms")
        self.quality = 0.0 if ms is None else max(0.08, min(1.0, 1.0 - ms / 650))
        self.dot_color = color
        dots = QWidget(); dots.setFixedHeight(14)
        dots.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.dots = dots
        dots.paintEvent = self._paint_dots
        lay.addWidget(dots)
        lay.addWidget(label(
            f"来源 {node.get('source','-')}" + ("   ·   ✓ 当前节点" if selected else ""),
            10, TEAL if selected else MUTED))

    def _tick(self):
        if self.hover_target > 0 or self.hover > 0.02:
            self.phase += 0.05
            self.hover += (self.hover_target - self.hover) * 0.16
            self.dots.update()
            self.update()

    def _paint_dots(self, _e):
        w = self.dots
        p = QPainter(w); p.setRenderHint(QPainter.Antialiasing)
        n = 12
        step = (w.width() - 8) / n
        for i in range(n):
            on = (i + 0.5) / n <= self.quality
            wave = 0.5 + 0.5 * math.sin(self.phase * 2.2 - i * 0.55)
            if on:
                c = QColor(self.dot_color)
                c.setAlpha(int(150 + wave * 105))
                r = 3.0 + wave * 1.1
            else:
                c = QColor(255, 255, 255, 34)
                r = 2.4
            p.setPen(Qt.NoPen); p.setBrush(c)
            p.drawEllipse(QPointF(6 + i * step + step / 2 - 3, 7), r, r)
        p.end()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath(); clip.addRoundedRect(rect, 14, 14)
        p.setClipPath(clip)
        # 玻璃底：上亮下暗 + 选中更亮
        dim = APPEARANCE.get("glass", 0.4)
        top_a = int((26 if self.selected else 15) * dim + self.hover * 14)
        g = QLinearGradient(rect.topLeft(), rect.bottomRight())
        g.setColorAt(0, QColor(255, 255, 255, top_a + 12))
        g.setColorAt(0.5, QColor(255, 255, 255, top_a // 2))
        g.setColorAt(1, QColor(0, 0, 0, 46))
        p.fillRect(rect, QBrush(g))
        # 指针光泽：径向光斑跟随鼠标
        if self.hover > 0.02:
            cx = rect.left() + rect.width() * self.shine.x()
            cy = rect.top() + rect.height() * self.shine.y()
            rg = QRadialGradient(QPointF(cx, cy), rect.width() * 0.55)
            rg.setColorAt(0, QColor(255, 255, 255, int(self.hover * 42)))
            rg.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(rect, QBrush(rg))
        # 顶部折射亮边
        hi = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.top() + 26))
        hi.setColorAt(0, QColor(255, 255, 255, int(26 + self.hover * 40)))
        hi.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(rect, QBrush(hi))
        p.setClipping(False)
        border = QColor(accent_color()) if self.selected else QColor(255, 255, 255, int(42 + self.hover * 90))
        if self.selected:
            border.setAlpha(190)
        p.setPen(QPen(border, 1.4 if self.selected else 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 14, 14)
        p.end()

    def enterEvent(self, e):
        self.hover_target = 1.0
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.hover_target = 0.0
        super().leaveEvent(e)

    def mouseMoveEvent(self, e):
        if self.width() and self.height():
            self.shine = QPointF(e.position().x() / self.width(),
                                 e.position().y() / self.height())
        super().mouseMoveEvent(e)

    def _ping_self(self, pill):
        pill.setText("测速中")
        node = dict(self.node)
        def work():
            ms = None
            try:
                if free_nodes is not None:
                    res = free_nodes.test_latency([node], limit=1)
                    ms = res[0].get("latency_ms") if res else None
            except Exception:
                ms = None
            QTimer.singleShot(0, lambda: self._ping_self_done(pill, ms))
        import threading
        threading.Thread(target=work, daemon=True).start()
        QTimer.singleShot(3000, lambda: self._ping_self_done(pill, None, True))

    def _ping_self_done(self, pill, ms, timeout=False):
        if pill.text() != "测速中":
            return
        if ms is not None:
            self.node["latency_ms"] = ms
            _c, txt = latency_style(ms)
            pill.setText(txt)
            pill.quality = max(0.08, min(1.0, 1.0 - ms / 650))
            self.quality = pill.quality
        else:
            _c, txt = latency_style(self.node.get("latency_ms"))
            pill.setText(txt)

    def mousePressEvent(self, _):
        self.clicked.emit(self.node)


# ---------------- 主窗口 ----------------
class AuroraWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AURORA · 极光代理")
        self.resize(1180, 760)
        self.setMinimumSize(1020, 660)
        self.nodes = list(DEMO_NODES)
        self.report = []
        self.current = self.nodes[0]
        self.connected = False
        self.threshold = 400          # 默认只留 <=400ms（你的偏好）
        self.mode = "智能"
        self.proto_filter = "全部"
        self.test_limit = 300
        self.proxy_port = 7890
        self.worker = None
        load_appearance()

        root = AuroraBackground()
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(18)
        outer.addWidget(self._build_nav())
        right = QVBoxLayout()
        right.setSpacing(14)
        right.addLayout(self._build_topbar())
        self.pages = QStackedWidget()
        self.pages.setStyleSheet("background:transparent;")
        self.page_home = self._build_home()
        self.page_nodes = self._build_nodes_page()
        self.page_sources = self._build_sources_page()
        self.page_logs = self._build_logs_page()
        self.page_settings = self._build_settings_page()
        for pg in (self.page_home, self.page_nodes, self.page_sources, self.page_logs, self.page_settings):
            self.pages.addWidget(pg)
        right.addWidget(self.pages, 1)
        outer.addLayout(right, 1)

        self.log("AURORA 已启动。当前为示例节点，点右上角「⚡ 一键获取节点」抓取真实免费节点。")
        self.refresh_all()

    # ---------- 导航轨 ----------
    def _build_nav(self):
        # SkillManager 侧栏：全透明，与背景连成一个平面，表面只属于卡片
        nav = QWidget(); nav.setStyleSheet("background:transparent;")
        nav.setFixedWidth(168)
        lay = QVBoxLayout(nav)
        lay.setContentsMargins(12, 20, 12, 16)
        lay.setSpacing(4)
        logo_row = QHBoxLayout(); logo_row.setSpacing(8)
        logo_row.setContentsMargins(14, 0, 0, 0)
        logo = QLabel("◉")
        logo.setFont(make_font(20, 600))
        logo.setStyleSheet(f"color:{TEAL};background:transparent;")
        logo_row.addWidget(logo)
        logo_row.addWidget(label("极光代理", 14, TEXT, bold=True))
        logo_row.addStretch(1)
        lay.addLayout(logo_row)
        aurora_sub = label("AURORA", 9, MUTED, bold=True)
        aurora_sub.setContentsMargins(14, 0, 0, 0)
        lay.addWidget(aurora_sub)
        lay.addSpacing(18)
        self.nav_btns = []
        for i, (icon, text) in enumerate([("⌂", "首页"), ("⬢", "节点"), ("☁", "订阅"), ("☰", "日志"), ("⚙", "设置")]):
            b = GlassButton(f"{icon}   {text}", variant="nav", size=12)
            b.setFixedHeight(38)
            b.clicked.connect(lambda _, idx=i: self.switch_page(idx))
            self.nav_btns.append(b)
            lay.addWidget(b)
        lay.addStretch(1)
        self.nav_status = label("● 未连接", 10, MUTED)
        self.nav_status.setAlignment(Qt.AlignLeft)
        self.nav_status.setContentsMargins(14, 0, 0, 0)
        lay.addWidget(self.nav_status)
        self._paint_nav(0)
        return nav

    def _paint_nav(self, active):
        for i, b in enumerate(self.nav_btns):
            b.set_active(i == active)

    def switch_page(self, idx):
        self.pages.setCurrentIndex(idx)
        # 页面切换淡入上浮动画
        page = self.pages.currentWidget()
        if page is not None:
            eff = QGraphicsOpacityEffect(page)
            page.setGraphicsEffect(eff)
            anim = QPropertyAnimation(eff, b"opacity", page)
            anim.setDuration(260); anim.setStartValue(0.0); anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.finished.connect(lambda: page.setGraphicsEffect(None))
            anim.start()
            self._page_anim = anim
        self._paint_nav(idx)
        if hasattr(self, "page_title"):
            self.page_title.setText(["首页", "节点", "订阅", "日志", "设置"][idx])

    # ---------- 顶栏 ----------
    def _build_topbar(self):
        bar = QHBoxLayout()
        title_box = QVBoxLayout(); title_box.setSpacing(0)
        self.page_title = label("首页", 23, TEXT, weight=700)
        title_box.addWidget(self.page_title)
        self.subtitle = label("低延迟优先 · 只留快节点", 11, MUTED)
        title_box.addWidget(self.subtitle)
        bar.addLayout(title_box)
        bar.addStretch(1)
        self.fetch_btn = gradient_button("⚡  一键获取节点")
        self.fetch_btn.clicked.connect(self.fetch_nodes)
        bar.addWidget(self.fetch_btn)
        return bar

    # ---------- 首页 ----------
    def _build_home(self):
        page = QWidget(); page.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(page); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(14)

        hero = card()
        h = QHBoxLayout(hero); h.setContentsMargins(28, 20, 28, 20); h.setSpacing(24)
        left = QVBoxLayout(); left.setSpacing(8)
        self.hero_status = label("未连接", 28, TEXT, weight=700)
        self.hero_node = label("", 14, "#D4D4D4")
        self.hero_hint = label("点中间光球连接 · 点节点卡片切换节点", 11, MUTED)
        left.addStretch(1)
        left.addWidget(self.hero_status)
        left.addWidget(self.hero_node)
        left.addWidget(self.hero_hint)
        left.addStretch(1)
        h.addLayout(left, 1)
        self.orb = ConnectOrb()
        self.orb.clicked.connect(self.toggle_connect)
        h.addWidget(self.orb, alignment=Qt.AlignCenter)
        right = QVBoxLayout(); right.setSpacing(6)
        self.hero_latency = LatencyGauge()
        right.addWidget(self.hero_latency, alignment=Qt.AlignCenter)
        # 模式分段
        mode_row = QHBoxLayout(); mode_row.setSpacing(8)
        self.ping_btn = gradient_button("⚡ 测延迟", size=11)
        self.ping_btn.clicked.connect(self.ping_current)
        mode_row.addWidget(self.ping_btn)
        self.mode_btns = {}
        for m in ("智能", "全局", "直连"):
            b = chip(m, active=(m == self.mode))
            b.clicked.connect(lambda _, mm=m: self.set_mode(mm))
            self.mode_btns[m] = b
            mode_row.addWidget(b)
        right.addLayout(mode_row)
        # 系统代理
        self.sysproxy_btn = StretchToggle("系统代理")
        self.sysproxy_btn.toggled.connect(lambda _on: self.toggle_system_proxy())
        right.addWidget(self.sysproxy_btn)
        right.addStretch(1)
        h.addLayout(right, 1)
        lay.addWidget(hero)

        # 统计行
        stats = QHBoxLayout(); stats.setSpacing(14)
        self.stat_labels = {}
        for key, title in [("count", "低延迟节点"), ("fastest", "最快延迟"), ("avg", "平均延迟"), ("sources", "可用数据源")]:
            c = FluidGlassCard(title)
            self.stat_labels[key] = c.value_label
            stats.addWidget(c, 1)
        lay.addLayout(stats)

        # 筛选 + 最快节点
        row = QHBoxLayout(); row.setSpacing(8)
        row.addWidget(label("只显示延迟", 12, MUTED))
        self.thresh_btns = {}
        for t in (150, 300, 400, 600, None):
            txt = "全部" if t is None else f"≤{t}ms"
            b = chip(txt, active=(t == self.threshold))
            b.clicked.connect(lambda _, tt=t: self.set_threshold(tt))
            self.thresh_btns[t] = b
            row.addWidget(b)
        row.addStretch(1)
        more = ghost_button("全部节点 →")
        more.clicked.connect(lambda: self.switch_page(1))
        row.addWidget(more)
        lay.addLayout(row)

        self.home_grid_host = QWidget(); self.home_grid_host.setStyleSheet("background:transparent;")
        self.home_grid = QGridLayout(self.home_grid_host)
        self.home_grid.setContentsMargins(0, 0, 0, 0); self.home_grid.setSpacing(14)
        lay.addWidget(self.home_grid_host)
        lay.addStretch(1)
        return page

    # ---------- 节点页 ----------
    def _build_nodes_page(self):
        page = QWidget(); page.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(page); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(12)
        row = QHBoxLayout(); row.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔍  搜索节点名 / 服务器 / 地区…")
        self.search.setFont(make_font(12, 400))
        self.search.setStyleSheet("QLineEdit{background:rgba(255,255,255,0.07);color:white;"
                                  "border:1px solid rgba(255,255,255,0.12);border-radius:14px;padding:11px 16px;}")
        self.search.textChanged.connect(lambda _: self.refresh_nodes_page())
        row.addWidget(self.search, 1)
        self.copy_btn = ghost_button("复制当前节点链接")
        self.copy_btn.clicked.connect(self.copy_current_link)
        row.addWidget(self.copy_btn)
        lay.addLayout(row)
        self.proto_row = QHBoxLayout(); self.proto_row.setSpacing(8)
        lay.addLayout(self.proto_row)
        self.nodes_count = label("", 11, MUTED)
        lay.addWidget(self.nodes_count)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}"
                             "QScrollBar:vertical{background:transparent;width:8px;}"
                             "QScrollBar::handle:vertical{background:rgba(255,255,255,0.22);border-radius:4px;}")
        self.nodes_host = QWidget(); self.nodes_host.setStyleSheet("background:transparent;")
        self.nodes_grid = QGridLayout(self.nodes_host)
        self.nodes_grid.setContentsMargins(0, 0, 6, 0); self.nodes_grid.setSpacing(14)
        scroll.setWidget(self.nodes_host)
        lay.addWidget(scroll, 1)
        return page

    # ---------- 订阅页 ----------
    def _build_sources_page(self):
        page = QWidget(); page.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(page); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(14)
        c = card()
        v = QVBoxLayout(c); v.setContentsMargins(22, 18, 22, 18); v.setSpacing(10)
        v.addWidget(label("数据源", 17, TEXT, bold=True))
        self.sources_text = label("尚未抓取。点右上角「⚡ 一键获取节点」后，这里显示每个源抓到多少条。", 12, MUTED)
        v.addWidget(self.sources_text)
        lay.addWidget(c)
        row = QHBoxLayout(); row.setSpacing(12)
        b1 = gradient_button("导出 Clash YAML（低延迟）")
        b1.clicked.connect(lambda: self.export_nodes("clash"))
        b2 = ghost_button("导出分享链接 v2ray.txt")
        b2.clicked.connect(lambda: self.export_nodes("links"))
        b3 = ghost_button("保存节点缓存 JSON")
        b3.clicked.connect(lambda: self.export_nodes("cache"))
        row.addWidget(b1); row.addWidget(b2); row.addWidget(b3); row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        return page

    # ---------- 日志 / 设置 ----------
    def _build_logs_page(self):
        page = QWidget(); page.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(page); lay.setContentsMargins(0, 0, 0, 0)
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(make_font(11, 400))
        self.log_view.setStyleSheet("QTextEdit{background:rgba(0,0,0,0.35);color:#E5E5E5;"
                                    "border:1px solid rgba(255,255,255,0.10);border-radius:18px;padding:16px;}")
        lay.addWidget(self.log_view)
        return page

    def _build_settings_page(self):
        page = QWidget(); page.setStyleSheet("background:transparent;")
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        inner = QWidget(); inner.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(inner); lay.setContentsMargins(0, 0, 6, 0); lay.setSpacing(14)
        lay.addWidget(self._build_appearance_card())
        c = card()
        v = QVBoxLayout(c); v.setContentsMargins(22, 18, 22, 18); v.setSpacing(12)
        v.addWidget(label("代理", 17, TEXT, weight=700))
        v.addWidget(label(f"本地代理端口：{self.proxy_port}（系统代理指向 127.0.0.1:{self.proxy_port}）", 12, TEXT))
        v.addWidget(label(f"每次测延迟节点数：前 {self.test_limit} 个", 12, TEXT))
        v.addWidget(label("默认只保留 ≤400ms 的低延迟节点，阈值可在首页切换（150 / 300 / 400 / 600 / 全部）。", 12, TEXT))
        v.addWidget(label("接内核：在 main.py 里实现 on_connect(node) / on_disconnect()，"
                          "把选中节点写成 sing-box / Xray 配置并启动进程即可，其余 UI 不用改。", 12, MUTED))
        v.addWidget(label("免费公共节点稳定性与隐私无保障，不要登录重要账号或传敏感数据。", 12, "#FBBF24"))
        lay.addWidget(c)
        lay.addStretch(1)
        scroll.setWidget(inner)
        outer = QVBoxLayout(page); outer.setContentsMargins(0,0,0,0)
        outer.addWidget(scroll)
        return page

    def _build_appearance_card(self):
        """设置·外观（参考 SkillManager ThemePicker）：主题模式/配色/强调色/壁纸/玻璃透明度。"""
        c = card()
        v = QVBoxLayout(c); v.setContentsMargins(22, 18, 22, 18); v.setSpacing(14)
        v.addWidget(label("外观", 17, TEXT, weight=700))

        # ① 主题模式
        row = QHBoxLayout(); row.setSpacing(10)
        row.addWidget(label("主题模式", 12, TEXT, bold=True))
        row.addStretch(1)
        self.mode_seg = {}
        for mode, name in (("light","亮色"),("dark","暗色"),("system","跟随系统")):
            b = chip(name, active=(APPEARANCE["mode"] == mode))
            b.clicked.connect(lambda _, m=mode: self.set_theme_mode(m))
            self.mode_seg[mode] = b
            row.addWidget(b)
        v.addLayout(row)

        # ② 主题配色：单色 + 渐变
        v.addWidget(label("主题配色", 12, TEXT, bold=True))
        self.preset_btns = {}
        for title, presets, grad in (("单色", COLOR_PRESETS, False), ("渐变", GRADIENT_PRESETS, True)):
            v.addWidget(label(title, 10, MUTED))
            grid = QGridLayout(); grid.setSpacing(6)
            # 纯黑默认（用户定版）放在单色组第一位
            items = ([(None,"纯黑","#2a2a2a","#000000")] if not grad else []) + [
                (pid, name, c, rest[-1] if rest else c) for pid, name, c, *rest in presets]
            for i, (pid, name, c1, c2) in enumerate(items):
                b = PresetSwatch(pid, name, c1, c2)
                b.selected = APPEARANCE["preset"] == pid
                b.clicked.connect(lambda _, pp=pid: self.set_preset(pp))
                self.preset_btns[pid] = b
                grid.addWidget(b, i // 6, i % 6)
            v.addLayout(grid)

        # ③ 强调色
        row = QHBoxLayout(); row.setSpacing(8)
        row.addWidget(label("强调色", 12, TEXT, bold=True))
        row.addStretch(1)
        self.accent_btns = {}
        for col in ACCENT_PRESETS:
            b = QPushButton()
            b.setFixedSize(26, 26); b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f"QPushButton{{background:{col};border-radius:13px;"
                            f"border:{'3px solid ' + TEXT if APPEARANCE['accent']==col else '1px solid rgba(128,128,128,0.4)'};}}")
            b.clicked.connect(lambda _, cc=col: self.set_accent(cc))
            self.accent_btns[col] = b
            row.addWidget(b)
        reset = ghost_button("重置")
        reset.clicked.connect(lambda: self.set_accent(None))
        row.addWidget(reset)
        v.addLayout(row)

        # ④ 应用壁纸
        v.addWidget(label("应用壁纸", 12, TEXT, bold=True))
        self.wallpaper_label = label(
            "当前壁纸：冬日壁纸（内置）" if APPEARANCE.get("winter")
            else f"当前壁纸：{os.path.basename(APPEARANCE['wallpaper'])}" if APPEARANCE["wallpaper"]
            else "未设置壁纸（当前使用主题背景）", 11, MUTED)
        v.addWidget(self.wallpaper_label)
        row = QHBoxLayout(); row.setSpacing(8)
        winter_btn = ghost_button("关闭冬日壁纸" if APPEARANCE.get("winter") else "冬日壁纸")
        winter_btn.clicked.connect(self.toggle_winter)
        row.addWidget(winter_btn)
        pick = ghost_button("选择图片" if not APPEARANCE["wallpaper"] else "更换图片")
        pick.clicked.connect(self.pick_wallpaper)
        row.addWidget(pick)
        clear = ghost_button("清除壁纸")
        clear.clicked.connect(self.clear_wallpaper)
        row.addWidget(clear)
        row.addStretch(1)
        v.addLayout(row)
        # 壁纸蒙版
        row = QHBoxLayout(); row.setSpacing(10)
        row.addWidget(label("壁纸蒙版", 11, TEXT))
        self.veil_slider = self._slider(0, 85, int(APPEARANCE["veil"]*100))
        self.veil_value = label(f"{int(APPEARANCE['veil']*100)}%", 11, MUTED)
        self.veil_slider.valueChanged.connect(self.set_veil)
        row.addWidget(self.veil_slider, 1); row.addWidget(self.veil_value)
        v.addLayout(row)
        # 沉浸 / 模糊开关
        for key, name, desc in (("immersive","沉浸模式","卡片更透，壁纸在间隙完整展示"),
                                ("blur","背景模糊","柔化整张壁纸，文字更易读")):
            t = StretchToggle(f"{name} · {desc}")
            t.set_on(bool(APPEARANCE[key]), animate=False)
            t.toggled.connect(lambda on, k=key: self.set_wallpaper_flag(k, on))
            v.addWidget(t)

        # ⑤ 卡片玻璃透明度
        row = QHBoxLayout(); row.setSpacing(10)
        row.addWidget(label("卡片玻璃透明度", 11, TEXT))
        self.glass_slider = self._slider(40, 100, int(APPEARANCE["glass"]*100))
        self.glass_value = label(f"{int(APPEARANCE['glass']*100)}%", 11, MUTED)
        self.glass_slider.valueChanged.connect(self.set_glass)
        row.addWidget(self.glass_slider, 1); row.addWidget(self.glass_value)
        v.addLayout(row)
        # 流体玻璃卡片透明度
        row = QHBoxLayout(); row.setSpacing(10)
        row.addWidget(label("流体卡透明度", 11, TEXT))
        self.fluid_slider = self._slider(10, 100, int(APPEARANCE.get("fluid_opacity",0.44)*100))
        self.fluid_value = label(f"{int(APPEARANCE.get('fluid_opacity',0.44)*100)}%", 11, MUTED)
        self.fluid_slider.valueChanged.connect(self.set_fluid_opacity)
        row.addWidget(self.fluid_slider, 1); row.addWidget(self.fluid_value)
        v.addLayout(row)
        return c

    def _slider(self, lo, hi, val):
        sl = QSlider(Qt.Horizontal)
        sl.setRange(lo, hi); sl.setValue(val)
        sl.setStyleSheet(
            "QSlider::groove:horizontal{height:5px;border-radius:2px;background:rgba(128,128,128,0.35);}"
            "QSlider::sub-page:horizontal{height:5px;border-radius:2px;background:#F2EFE8;}"
            "QSlider::handle:horizontal{width:16px;height:16px;margin:-6px 0;border-radius:8px;"
            "background:white;border:1px solid rgba(128,128,128,0.5);}")
        return sl

    # ---- 外观应用 ----
    def _apply_appearance(self, rebuild=False):
        save_appearance()
        for w in CARD_WIDGETS:
            try: w.setStyleSheet(card_style())
            except Exception: pass
        if rebuild:
            self._rebuild_ui()
        else:
            self.centralWidget().update()
            self.update()

    def _rebuild_ui(self):
        page_idx = self.pages.currentIndex() if hasattr(self, "pages") else 4
        CARD_WIDGETS.clear()
        root = AuroraBackground()
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(18, 18, 18, 18); outer.setSpacing(18)
        outer.addWidget(self._build_nav())
        right = QVBoxLayout(); right.setSpacing(14)
        right.addLayout(self._build_topbar())
        self.pages = QStackedWidget(); self.pages.setStyleSheet("background:transparent;")
        self.page_home = self._build_home()
        self.page_nodes = self._build_nodes_page()
        self.page_sources = self._build_sources_page()
        self.page_logs = self._build_logs_page()
        self.page_settings = self._build_settings_page()
        for pg in (self.page_home, self.page_nodes, self.page_sources, self.page_logs, self.page_settings):
            self.pages.addWidget(pg)
        right.addWidget(self.pages, 1)
        outer.addLayout(right, 1)
        self.orb.connected = self.connected
        self.orb.level = 0.97 if self.connected else 0.10
        self.switch_page(page_idx)
        self.refresh_all()

    def set_theme_mode(self, mode):
        global LIGHT_MODE, TEXT, MUTED
        APPEARANCE["mode"] = mode
        if mode == "system":
            try:
                scheme = QApplication.instance().styleHints().colorScheme()
                LIGHT_MODE = str(scheme).endswith("Light")
            except Exception:
                LIGHT_MODE = False
        else:
            LIGHT_MODE = mode == "light"
        TEXT, MUTED = ("#26231d", "#8d877d") if LIGHT_MODE else ("#F2EFE8", "#A8A39A")
        self._apply_appearance(rebuild=True)
        self.log(f"主题模式：{mode}")

    def set_preset(self, pid):
        APPEARANCE["preset"] = pid
        for k, b in self.preset_btns.items():
            b.selected = k == pid; b.update()
        self._apply_appearance()
        self.log(f"主题配色：{pid or '纯黑'}")

    def set_accent(self, col):
        APPEARANCE["accent"] = col
        self._apply_appearance(rebuild=True)
        self.log(f"强调色：{col or '重置'}")

    def pick_wallpaper(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择壁纸图片", "", "图片 (*.jpg *.jpeg *.png *.webp *.bmp)")
        if path:
            APPEARANCE["wallpaper"] = path
            AuroraBackground._pixmap_path = None
            self._apply_appearance(rebuild=True)
            self.log(f"壁纸已设置：{os.path.basename(path)}")

    def toggle_winter(self):
        APPEARANCE["winter"] = not APPEARANCE.get("winter")
        AuroraBackground._pixmap_path = None
        if APPEARANCE["winter"]:
            # 冬日壁纸推荐档位：蒙版 35% + 玻璃 70% + 沉浸开 + 模糊关，壁纸清晰透出
            APPEARANCE.update(veil=0.35, glass=0.70, immersive=True, blur=False)
        self._apply_appearance(rebuild=True)
        self.log("冬日壁纸：" + ("开" if APPEARANCE["winter"] else "关"))

    def clear_wallpaper(self):
        APPEARANCE["wallpaper"] = None
        self._apply_appearance(rebuild=True)

    def set_veil(self, val):
        APPEARANCE["veil"] = val / 100
        self.veil_value.setText(f"{val}%")
        save_appearance(); self.centralWidget().update()

    def set_wallpaper_flag(self, key, on):
        APPEARANCE[key] = on
        self._apply_appearance()

    def set_fluid_opacity(self, val):
        APPEARANCE["fluid_opacity"] = val / 100
        self.fluid_value.setText(f"{val}%")
        save_appearance()
        for card_w in self.findChildren(FluidGlassCard):
            card_w.apply_opacity()

    def set_glass(self, val):
        APPEARANCE["glass"] = val / 100
        self.glass_value.setText(f"{val}%")
        save_appearance()
        for w in CARD_WIDGETS:
            try: w.setStyleSheet(card_style())
            except Exception: pass

    # ---------- 逻辑 ----------
    def log(self, msg):
        ts = time.strftime("%H:%M:%S")
        if hasattr(self, "log_view"):
            self.log_view.append(f"[{ts}] {msg}")

    def filtered_nodes(self):
        nodes = [n for n in self.nodes if n.get("latency_ms") is not None]
        if self.threshold is not None:
            nodes = [n for n in nodes if n["latency_ms"] <= self.threshold]
        return sorted(nodes, key=lambda n: n["latency_ms"])

    def refresh_all(self):
        nodes = self.filtered_nodes()
        if nodes and self.current not in nodes:
            self.current = nodes[0]
        # Hero
        self.hero_status.setText("已连接" if self.connected else "未连接")
        self.hero_node.setText(f"{self.current.get('name','-')}  ·  {str(self.current.get('type','')).upper()}")
        ms = self.current.get("latency_ms")
        color, txt = latency_style(ms)
        self.hero_latency.set_ms(ms)
        self.nav_status.setText("● 已连接" if self.connected else "● 未连接")
        self.nav_status.setStyleSheet(f"color:{TEAL if self.connected else MUTED};background:transparent;")
        # 统计
        self.stat_labels["count"].setText(str(len(nodes)))
        self.stat_labels["fastest"].setText(f"{nodes[0]['latency_ms']} ms" if nodes else "--")
        self.stat_labels["avg"].setText(f"{round(sum(n['latency_ms'] for n in nodes)/len(nodes))} ms" if nodes else "--")
        ok_sources = sum(1 for r in self.report if not r.get("error") and r.get("count"))
        self.stat_labels["sources"].setText(f"{ok_sources} / {len(self.report)}" if self.report else "--")
        # 首页最快 6 个
        self._clear_grid(self.home_grid)
        for i, n in enumerate(nodes[:6]):
            c = NodeCard(n, selected=(n is self.current))
            c.clicked.connect(self.select_node)
            self.home_grid.addWidget(c, i // 3, i % 3)
        self.refresh_nodes_page()
        if self.report:
            lines = []
            for r in self.report:
                lines.append(f"{'✓' if not r.get('error') else '✗'}  {r['source']}：{r['count']} 条"
                             + (f"（{r['error']}）" if r.get("error") else ""))
            self.sources_text.setText("\n".join(lines))

    def refresh_nodes_page(self):
        if not hasattr(self, "nodes_grid"):
            return
        # 协议筛选 chips（按现有数据动态生成）
        protos = ["全部"] + sorted({str(n.get("type", "")).lower() for n in self.nodes if n.get("type")})
        while self.proto_row.count():
            item = self.proto_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for p in protos:
            b = chip(p.upper() if p != "全部" else p, active=(p == self.proto_filter))
            b.clicked.connect(lambda _, pp=p: self.set_proto(pp))
            self.proto_row.addWidget(b)
        self.proto_row.addStretch(1)
        # 列表
        kw = self.search.text().strip().lower() if hasattr(self, "search") else ""
        nodes = self.filtered_nodes()
        if self.proto_filter != "全部":
            nodes = [n for n in nodes if str(n.get("type", "")).lower() == self.proto_filter]
        if kw:
            nodes = [n for n in nodes if kw in (n.get("name", "") + n.get("server", "")).lower()]
        self.nodes_count.setText(f"显示 {len(nodes)} 个低延迟节点（阈值 "
                                 f"{'全部' if self.threshold is None else '≤' + str(self.threshold) + 'ms'}，按延迟升序）")
        self._clear_grid(self.nodes_grid)
        for i, n in enumerate(nodes[:120]):  # 卡片墙最多渲染 120 个，避免卡顿
            c = NodeCard(n, selected=(n is self.current))
            c.clicked.connect(self.select_node)
            self.nodes_grid.addWidget(c, i // 3, i % 3)
        self.nodes_grid.setRowStretch((len(nodes[:120]) // 3) + 1, 1)

    @staticmethod
    def _clear_grid(grid):
        while grid.count():
            item = grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def select_node(self, node):
        self.current = node
        self.log(f"选中节点：{node.get('name')}（{node.get('latency_ms')} ms）")
        if self.connected:
            self.on_connect(node)
        self.refresh_all()

    def set_threshold(self, t):
        self.threshold = t
        for tt, b in self.thresh_btns.items():
            b.set_active(tt == t)
        self.log(f"延迟阈值切换为 {'全部' if t is None else '≤' + str(t) + 'ms'}，高延迟节点已剔除显示")
        self.refresh_all()

    def set_proto(self, p):
        self.proto_filter = p
        self.refresh_nodes_page()

    def set_mode(self, m):
        self.mode = m
        for mm, b in self.mode_btns.items():
            b.set_active(mm == m)
        self.log(f"代理模式：{m}")

    def ping_current(self):
        """测延迟特效按钮：仪表脉冲扩散 + 真测当前节点延迟。"""
        self.hero_latency.start_pulse()
        self.ping_btn.setText("测速中…")
        node = dict(self.current)
        def work():
            ms = None
            try:
                if free_nodes is not None:
                    res = free_nodes.test_latency([node], limit=1)
                    ms = res[0].get("latency_ms") if res else None
            except Exception:
                ms = None
            QTimer.singleShot(0, lambda: self._ping_done(ms))
        import threading
        threading.Thread(target=work, daemon=True).start()
        QTimer.singleShot(2600, lambda: self._ping_done(None, timeout=True))

    def _ping_done(self, ms, timeout=False):
        if not self.hero_latency.testing:
            return
        self.hero_latency.stop_pulse()
        self.ping_btn.setText("⚡ 测延迟")
        if ms is not None:
            self.current["latency_ms"] = ms
            self.hero_latency.set_ms(ms)
            self.log(f"当前节点延迟：{ms} ms")
            self.refresh_all()
        elif not timeout:
            self.log("当前节点测速无响应（示例节点或不可达）")

    def toggle_connect(self):
        self.connected = not self.connected
        self.orb.connected = self.connected
        if self.connected:
            self.on_connect(self.current)
            self.log(f"连接：{self.current.get('name')}")
        else:
            self.on_disconnect()
            self.log("已断开")
        self.refresh_all()

    # ===== 接内核钩子：把你的 sing-box / Xray 启动逻辑写这里 =====
    # ---- sing-box 内核（内置 sing-box.exe，本地 mixed 7890） ----
    def _singbox_path(self):
        for base in (getattr(sys, "_MEIPASS", ""), os.path.dirname(os.path.abspath(__file__)),
                     os.path.dirname(os.path.abspath(sys.executable))):
            if base:
                cand = os.path.join(base, "sing-box.exe")
                if os.path.exists(cand):
                    return cand
        return None

    @staticmethod
    def _outbound(node):
        c = dict(node.get("clash") or {})
        t = str(c.get("type") or node.get("type") or "").lower()
        ob = {"type": t, "tag": "proxy", "server": c.get("server") or node.get("server"),
              "server_port": int(c.get("port") or node.get("port") or 443)}
        tls = {"enabled": True, "insecure": bool(c.get("skip-cert-verify")),
               "server_name": c.get("sni") or c.get("servername") or ob["server"]}
        if c.get("alpn"):
            tls["alpn"] = c["alpn"]
        if t in ("ss", "shadowsocks"):
            ob.update(type="shadowsocks", method=c.get("cipher", "aes-256-gcm"),
                      password=c.get("password", ""))
        elif t == "vmess":
            ob.update(uuid=c.get("uuid", ""), security=c.get("cipher", "auto"),
                      alter_id=int(c.get("alterId") or 0))
            if c.get("tls"):
                ob["tls"] = tls
        elif t == "vless":
            ob.update(uuid=c.get("uuid", ""), flow=c.get("flow", ""))
            if c.get("tls") or ob["server_port"] == 443:
                ob["tls"] = tls
            if c.get("reality-opts"):
                ob["tls"] = {**tls, "reality": {"enabled": True,
                    "public_key": c["reality-opts"].get("public-key", ""),
                    "short_id": c["reality-opts"].get("short-id", "")},
                    "utls": {"enabled": True, "fingerprint": c.get("client-fingerprint", "chrome")}}
        elif t == "trojan":
            ob.update(password=c.get("password", ""), tls=tls)
        elif t in ("hysteria2", "hy2"):
            ob.update(type="hysteria2", password=c.get("password") or c.get("auth", ""), tls=tls)
            if c.get("obfs"):
                ob["obfs"] = {"type": c["obfs"], "password": c.get("obfs-password", "")}
        elif t == "hysteria":
            ob.update(auth_str=c.get("auth-str") or c.get("password", ""), tls=tls)
        elif t in ("http", "socks5", "socks"):
            ob["type"] = "http" if t == "http" else "socks"
            if c.get("username"):
                ob.update(username=c["username"], password=c.get("password", ""))
            if c.get("tls"):
                ob["tls"] = tls
        else:
            return None
        net = str(c.get("network") or "").lower()
        if net == "ws":
            ws = c.get("ws-opts") or {}
            ob["transport"] = {"type": "ws", "path": ws.get("path", "/"),
                               "headers": ws.get("headers") or {}}
        elif net == "grpc":
            ob["transport"] = {"type": "grpc",
                               "service_name": (c.get("grpc-opts") or {}).get("grpc-service-name", "")}
        return ob

    def on_connect(self, node):
        import subprocess, tempfile
        self.on_disconnect(quiet=True)
        exe = self._singbox_path()
        ob = self._outbound(node)
        if not exe:
            self.log("[内核] 没找到 sing-box.exe，无法真正连接")
            return
        if not ob:
            self.log(f"[内核] 不支持的协议：{node.get('type')}，换个节点试试")
            return
        cfg = {"log": {"level": "warn"},
               "inbounds": [{"type": "mixed", "tag": "in", "listen": "127.0.0.1",
                             "listen_port": self.proxy_port}],
               "outbounds": [ob, {"type": "direct", "tag": "direct"}],
               "route": {"final": "proxy"}}
        cfg_path = os.path.join(tempfile.gettempdir(), "aurora-singbox.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self._kernel = subprocess.Popen([exe, "run", "-c", cfg_path],
                                            stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL, creationflags=flags)
            self.log(f"[内核] sing-box 已启动：{node.get('name')} → 127.0.0.1:{self.proxy_port}")
        except Exception as e:
            self.log(f"[内核] 启动失败：{e}")

    def on_disconnect(self, quiet=False):
        proc = getattr(self, "_kernel", None)
        if proc and proc.poll() is None:
            proc.terminate()
            if not quiet:
                self.log("[内核] sing-box 已停止")
        self._kernel = None

    def toggle_system_proxy(self):
        """Windows：写注册表开关系统代理（真实生效）；非 Windows 只提示。"""
        if sys.platform != "win32":
            self.log("系统代理开关仅 Windows 生效")
            return
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
                                 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE)
            try:
                enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
            except FileNotFoundError:
                enabled = 0
            if enabled:
                winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 0)
                self.sysproxy_btn.set_on(False)
                self.log("系统代理已关闭")
            else:
                winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, f"127.0.0.1:{self.proxy_port}")
                winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1)
                self.sysproxy_btn.set_on(True)
                self.log(f"系统代理已开启 → 127.0.0.1:{self.proxy_port}")
            winreg.CloseKey(key)
        except Exception as e:
            self.log(f"系统代理切换失败：{e}")

    def fetch_nodes(self):
        if self.worker and self.worker.isRunning():
            return
        self.fetch_btn.set_loading(True, "抓取中")
        self.worker = FetchWorker(self.test_limit)
        self.worker.progress.connect(lambda m: (self.log(m), self.subtitle.setText(m)))
        self.worker.done.connect(self.on_fetch_done)
        self.worker.failed.connect(self.on_fetch_failed)
        self.worker.start()

    def on_fetch_done(self, nodes, report):
        self.nodes, self.report = nodes, report
        low = self.filtered_nodes()
        self.current = low[0] if low else (nodes[0] if nodes else self.current)
        self.fetch_btn.set_loading(False, "⚡  一键获取节点")
        self.subtitle.setText(f"抓取完成：共 {len(nodes)} 个，≤{self.threshold}ms 低延迟 {len(low)} 个")
        self.log(f"抓取完成：去重 {len(nodes)} 个，低延迟保留 {len(low)} 个，高延迟/不可用已剔除显示")
        self.refresh_all()

    def on_fetch_failed(self, err):
        self.fetch_btn.set_loading(False, "⚡  一键获取节点")
        self.subtitle.setText("抓取失败，看日志页")
        self.log(f"抓取失败：{err}")

    def copy_current_link(self):
        btn = getattr(self, "copy_btn", None)
        if btn is not None:
            old = btn.text()
            btn.setText("✓ 已复制")
            QTimer.singleShot(1600, lambda: btn.setText(old))
        link = self.current.get("link")
        if link:
            QApplication.clipboard().setText(link)
            self.log("当前节点分享链接已复制到剪贴板")
        else:
            self.log("当前节点没有分享链接（Clash 配置型节点，可在订阅页导出 YAML）")

    def export_nodes(self, kind):
        nodes = self.filtered_nodes()
        if free_nodes is None:
            self.log("未找到 free_nodes.py，无法导出")
            return
        try:
            if kind == "clash":
                path = os.path.abspath("aurora-clash.yaml")
                open(path, "w", encoding="utf-8").write(free_nodes.export_clash_yaml(nodes))
            elif kind == "links":
                path = os.path.abspath("aurora-v2ray.txt")
                open(path, "w", encoding="utf-8").write(free_nodes.export_share_links(nodes))
            else:
                path = os.path.abspath("nodes_cache.json")
                free_nodes.save_cache(nodes, path)
            self.log(f"已导出 {len(nodes)} 个低延迟节点 → {path}")
            self.subtitle.setText(f"已导出 → {path}")
        except Exception as e:
            self.log(f"导出失败：{e}")


def main():
    app = QApplication(sys.argv)
    app.setFont(make_font(12, 400))
    win = AuroraWindow()
    win.show()
    # 截图模式：python main.py --screenshot out.png [--page 1]
    if "--screenshot" in sys.argv:
        out = sys.argv[sys.argv.index("--screenshot") + 1]
        if "--page" in sys.argv:
            win.switch_page(int(sys.argv[sys.argv.index("--page") + 1]))
        if "--tide" in sys.argv:  # 截图演示潮汐涨潮中
            win.orb.level = 0.62
        if "--hover" in sys.argv:  # 截图演示悬停膨胀+光泽
            win.fetch_btn.hover = 1.0
            win.fetch_btn.shine_x = 0.35
        if "--connected" in sys.argv:
            win.connected = True
            win.orb.connected = True
            win.refresh_all()
        def grab():
            win.grab().save(out)
            print("saved", out)
            app.quit()
        QTimer.singleShot(900, grab)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
