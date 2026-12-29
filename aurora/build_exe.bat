@echo off
chcp 65001 >nul
echo 安装依赖...
python -m pip install --upgrade PySide6 pyinstaller
if not exist sing-box.exe (
  echo 下载 sing-box 内核...
  powershell -Command "Invoke-WebRequest https://gh-proxy.com/https://github.com/SagerNet/sing-box/releases/download/v1.11.15/sing-box-1.11.15-windows-amd64.zip -OutFile singbox.zip; Expand-Archive -Force singbox.zip sb; Copy-Item sb\sing-box-1.11.15-windows-amd64\sing-box.exe .; Remove-Item -Recurse sb,singbox.zip"
)
if not exist winter.jpg powershell -Command "Invoke-WebRequest https://cdn.jsdelivr.net/gh/Wangpig777/SkillManager@main/public/winter.jpg -OutFile winter.jpg"
echo 打包 Aurora.exe ...
python -m PyInstaller --noconfirm --windowed --onefile --name Aurora --add-data "winter.jpg;." --add-data "aurora-settings.json;." --add-binary "sing-box.exe;." main.py
echo.
echo 完成：dist\Aurora.exe
pause
