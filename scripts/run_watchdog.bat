@echo off
chcp 65001 >nul
cd /d "%~dp0\.."

echo 启动看门狗（守护 fake_onebot + bot.py）...
echo 参数会原样传给 tools\watchdog.py，例如： run_watchdog.bat --no-fake
echo.
python tools\watchdog.py %*
pause
