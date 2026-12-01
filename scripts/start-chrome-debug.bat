@echo off
chcp 65001 >nul
setlocal

REM ============================================================
REM  启动一个「带远程调试端口」的 Chrome，供采集端通过 CDP 接管。
REM  注意：
REM   1. 必须用独立的 user-data-dir，否则已在运行的 Chrome 不会开调试端口
REM   2. 这个窗口里需要手动登录一次 抖音 / 小红书，登录态会保存在该 profile
REM   3. 采集期间请保持这个 Chrome 不要关闭
REM ============================================================

set PORT=9222
set PROFILE=%LOCALAPPDATA%\HotRankChrome

set CHROME=
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" set CHROME=C:\Program Files\Google\Chrome\Application\chrome.exe
if not defined CHROME if exist "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe" set CHROME=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe
if not defined CHROME if exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" set CHROME=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe
if not defined CHROME if exist "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" set CHROME=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe

if not defined CHROME (
  echo [x] 没有找到 Chrome / Edge，请手动修改本脚本里的路径
  pause
  exit /b 1
)

echo [i] 浏览器: %CHROME%
echo [i] 调试端口: %PORT%
echo [i] 独立配置目录: %PROFILE%
echo.
echo 打开的窗口里请分别登录 抖音 和 小红书，登录完成后回到这个黑窗口按任意键继续。
echo.

start "" "%CHROME%" --remote-debugging-port=%PORT% --user-data-dir="%PROFILE%" --no-first-run --no-default-browser-check "https://www.douyin.com/" "https://www.xiaohongshu.com/explore"

timeout /t 8 >nul
echo.
echo [i] 正在检测调试端口 ...
powershell -NoProfile -Command "try { $r=Invoke-WebRequest -Uri 'http://127.0.0.1:%PORT%/json/version' -UseBasicParsing -TimeoutSec 5; Write-Host '[ok] 调试端口可用'; ($r.Content | ConvertFrom-Json).Browser } catch { Write-Host '[x] 调试端口不可用，请确认上面的 Chrome 已启动' }"

echo.
echo 登录完成后，在 crawler 目录执行以下命令自检：
echo     .venv\Scripts\python.exe -m app.main check
echo.
pause
