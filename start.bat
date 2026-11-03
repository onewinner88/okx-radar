@echo off
chcp 65001 >nul
cd /d "%~dp0"

python --version >nul 2>nul
if errorlevel 1 (
  echo.
  echo  [错误] 未找到 Python。请先安装 Python 3.9+ 并勾选 "Add to PATH"。
  echo.
  pause
  exit /b 1
)

echo.
echo   OKX 链币雷达 正在启动...
echo   浏览器会自动打开；若没有，请访问控制台打印的地址。
echo.
python run.py
pause
