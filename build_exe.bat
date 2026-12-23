@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   明月栞那 Q版桌宠 - Windows 一键打包 EXE
echo ============================================
echo.

set "PY=C:\Users\22745\AppData\Local\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=python"

echo [1/3] 安装并检查依赖 PyQt6 与 PyInstaller
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt pyinstaller
if errorlevel 1 (
    echo [错误] 依赖安装失败，请检查网络或代理设置。
    if not defined CI pause
    exit /b 1
)

echo [2/3] 正在打包单文件 EXE
"%PY%" -m PyInstaller --noconfirm --clean --onefile --windowed --name "KannaPet" --icon "assets\app_icon.ico" --add-data "assets;assets" --add-data "quotes.json;." --add-data "events.json;." --add-data "provinces_cities.json;." pet.py
if errorlevel 1 (
    echo [错误] PyInstaller 打包失败，请查看上方报错。
    if not defined CI pause
    exit /b 1
)

echo.
echo [3/3] 打包完成
echo 输出文件 dist 目录下的 KannaPet.exe
echo 首次运行会在 exe 同目录生成 config.json 保存偏好
echo.
if not defined CI pause
