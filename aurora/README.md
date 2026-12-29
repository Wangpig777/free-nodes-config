# AURORA · 极光代理（原创 UI，Python 版）

不照搬 Clash Verge 的布局：深空底色 + 极光渐变光晕 + 毛玻璃卡片 +
中央呼吸连接光球 + 节点卡片墙。PySide6 实现，Windows 上打包成单个 exe。

## 运行（开发）
```bat
pip install PySide6
python main.py
```
`free_nodes.py` 必须和 `main.py` 在同一目录（一键获取节点靠它）。

## 打包 exe（Windows，Python 3.13）
```bat
pip install PySide6 pyinstaller
pyinstaller --noconfirm --windowed --onefile --name Aurora main.py
```
产物在 `dist\Aurora.exe`。也可以双击 `build_exe.bat` 一键打包。

## 已实现
- ⚡ 一键获取节点：并发抓 7 个源（节点手册 / freeip / fastsocks / Telegram 4 频道），去重
- 自动测延迟，默认只保留 ≤400ms 低延迟节点（首页可切 150/300/400/600/全部）
- 节点卡片墙：搜索、协议筛选、延迟颜色徽标+延迟条、点击选中、复制分享链接
- 智能 / 全局 / 直连模式切换；统计卡（低延迟数 / 最快 / 平均 / 数据源）
- 导出 Clash YAML / v2ray 分享链接 / 节点缓存 JSON（只导出低延迟节点）
- 系统代理开关：Windows 写注册表真实生效（指向 127.0.0.1:7890）
- 日志页、订阅源报告页、设置页

## 待你接的部分（就一个钩子）
连接内核没内置。在 `main.py` 的 `AuroraWindow.on_connect(node)` /
`on_disconnect()` 里，把选中节点写成 sing-box / Xray 配置并启动/停止进程，
本地监听 7890 端口即可，UI 其余部分不用改。
节点字段：`name / type / server / port / source / link / clash / latency_ms`。

## 注意
免费公共节点稳定性与隐私无保障，不要登录重要账号或传敏感数据。
延迟为 TCP 连接耗时，仅供排序参考，以你本地网络实测为准。

## 交互优化（LeiBox 思路，Qt 原生重绘）
按钮交互参考 LeiBox 的 liquid-glass-button / liquid-glass-action-button /
liquid-glass-card（React/WebGL 组件无法直接进 PySide6，故原生重绘同款手感）：
悬停弹性膨胀 + 光泽跟随指针 + 外发光，按下回弹收缩，抓取时三点呼吸加载，
节点卡片悬停浮起带青色投影。LeiBox Skill 已装在 Muse 里，
以后做网页界面可直接检索它的 142+ 组件源码接入。
系统代理开关参考 DawnUI 的 stretch-toggle（滑块移动中拉长、到位回弹），
同样为 Qt 原生重绘。DawnUI Skill 也已装进 Muse（387 个微交互组件离线可用），
与 LeiBox 配合：LeiBox 出框架组件源码，DawnUI 出微交互手感。
主题（2026-12-29 用户定版）：纯黑底 + 白色可交互动画按钮——主按钮/选中态
白底黑字，次按钮白描边玻璃，悬停膨胀发光、光泽跟随、按下回弹；
连接光球已连接为白球、未连接为灰球；延迟徽标黑白灰阶（越快越白）。
延迟显示（2026-12-29 优化）：首页点状弧线仪表盘（DawnUI budget-gauge 思路，
圆点黑白渐变点亮、数字滚动计数、极速/流畅/一般/偏慢等级），节点卡片
12 点点阵条（点亮越多越快）。全部按钮统一流体玻璃黑白渐变：液态金属
白→灰→白渐变、液滴高光随指针流动、顶部折射亮边+底部暗边、点击涟漪、
磁吸偏移、主按钮流光周期扫过；导航/芯片/模式/筛选全是同一套活按钮。
连接按钮（2026-12-29）：潮汐进度（DawnUI tide-progress 思路）——玻璃球内
双层波浪液面，点连接涨潮至满（涨潮中显示百分比）、断开退潮至低位，
满潮显示电源符号，液面黑白渐变带高光线。
扁平化（2026-12-29 用户反馈）：去掉膨胀感——按钮悬停不放大、不磁吸，
强光晕/厚投影/浓高光收掉；背景压纯黑（光晕几乎去掉），按钮与卡片
半透明玻璃（低 alpha 白渐变 + 细边框），动画只留轻微光泽、涟漪、按压微沉。
参考 SkillManager UI（2026-12-29，用户 GitHub 项目 Wangpig777/SkillManager，
Tauri+Vue）：侧栏全透明与背景连成平面、导航横向行（选中淡底+白字、
圆角 8、左对齐）、卡片半透明毛玻璃圆角 12、暖灰文字（#F2EFE8/#A8A39A）、
按钮药丸形悬停上浮 1px；配色保留用户定的黑白（不用其靛蓝强调色）。
设置·外观（2026-12-29，照 SkillManager ThemePicker 写入）：主题模式
（亮色/暗色/跟随系统）、主题配色单色 10 + 渐变 10（另加纯黑默认）、
强调色 8 色 + 重置、应用壁纸（选图/清除/蒙版滑杆/沉浸模式/背景模糊）、
卡片玻璃透明度滑杆（40–100%）。全部即时生效并持久化到同目录
aurora-settings.json，下次启动自动恢复。
冬日壁纸：内置 winter.jpg（来自 SkillManager），设置·外观里点「冬日壁纸」
开关；开启时自动套推荐档位——壁纸蒙版 35%、卡片玻璃透明度 70%、
沉浸模式开、背景模糊关。随包 aurora-settings.json 默认即冬日壁纸开。
动效组件（DawnUI 原生重绘）：统计卡 = glass-metrics 第四种 chrome
流体玻璃卡片（#eef2f3/#6c7780/#11171d，深色烟雾流动、指针搅动）；
节点卡星标 = star-spark（旋转弹入+火花）；复制按钮 = copy-done
（变 ✓ 已复制）；连接球 = tide-progress 潮汐；开关 = stretch-toggle
拉伸；延迟 = budget-gauge 点阵仪表；页面切换淡入；按钮涟漪/光泽跟随。
