@echo off
chcp 65001 >nul
echo 安装依赖...
python -m pip install --upgrade PySide6 pyinstaller
echo 打包 Aurora.exe ...
python -m PyInstaller --noconfirm --windowed --onefile --name Aurora --add-data "winter.jpg;." main.py
echo.
echo 完成：dist\Aurora.exe
pause
