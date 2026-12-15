@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0\.."

echo ============================================================
echo  本地启动：假 OneBot 协议端 + NoneBot2（不接 QQ）
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [x] 找不到 python，请先安装 Python 并加入 PATH
    pause
    exit /b 1
)

echo [1/2] 在新窗口启动假协议端 FakeOneBot ...
start "FakeOneBot" cmd /k "chcp 65001 >nul ^& python tools\fake_onebot.py"
timeout /t 2 /nobreak >nul

echo [2/2] 启动 bot.py（日志同时写入 logs\bot-YYYY-MM-DD.log）
echo.
python bot.py
echo.
echo bot.py 已退出。
pause
