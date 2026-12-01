@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title 热榜雷达 - 一键接入抖音 / 小红书

set "PORT=9222"
set "ROOT=%~dp0.."
set "PROFILE=%LOCALAPPDATA%\HotRankChrome"
set "PY=%ROOT%\crawler\.venv\Scripts\python.exe"
set "PYTHONIOENCODING=utf-8"

echo.
echo ========================================================
echo    热榜雷达 - 抖音 / 小红书 一键接入
echo ========================================================
echo   本脚本会：启动带调试端口的 Chrome -^> 等你登录
echo             -^> 自检 -^> 自动启用任务并跑一次首采
echo ========================================================
echo.

if not exist "%PY%" (
  echo [x] 没找到 Python 虚拟环境：
  echo     %PY%
  echo.
  echo     请先在 crawler 目录执行：
  echo       python -m venv .venv
  echo       .venv\Scripts\python.exe -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
  echo.
  pause
  exit /b 1
)

REM ---------- 定位浏览器 ----------
set "CHROME="
for %%P in (
  "C:\Program Files\Google\Chrome\Application\chrome.exe"
  "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
  "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
  "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
  "C:\Program Files\Microsoft\Edge\Application\msedge.exe"
) do (
  if not defined CHROME if exist %%P set "CHROME=%%~P"
)
if not defined CHROME (
  echo [x] 没找到 Chrome / Edge，请手动把浏览器路径写进本脚本的 CHROME 变量
  pause
  exit /b 1
)

REM ---------- 端口是否已就绪 ----------
call :check_port
if "%PORT_OPEN%"=="1" (
  echo [i] 调试端口 %PORT% 已在运行，复用现有浏览器
  goto :wait_login
)

echo [i] 浏览器: %CHROME%
echo [i] 调试端口: %PORT%
echo [i] 独立配置目录: %PROFILE%
echo [i] 正在启动 Chrome ...
start "" "%CHROME%" --remote-debugging-port=%PORT% --user-data-dir="%PROFILE%" --no-first-run --no-default-browser-check "https://www.douyin.com/" "https://www.xiaohongshu.com/explore"

set /a _try=0
:poll
timeout /t 1 >nul
set /a _try+=1
call :check_port
if "%PORT_OPEN%"=="1" goto :port_ok
if %_try% lss 25 goto :poll
echo.
echo [x] 调试端口 25 秒内未就绪。
echo     常见原因：该配置目录已被另一个 Chrome 实例占用。
echo     解决：把已经打开的 HotRankChrome 窗口全部关闭后重试。
echo.
pause
exit /b 1

:port_ok
echo [i] 调试端口已就绪

:wait_login
echo.
echo ========================================================
echo   请在那个 Chrome 窗口里完成登录：
echo     1. 抖音      -^> 右上角「登录」扫码
echo     2. 小红书    -^> 右上角「登录」扫码
echo.
echo   登录完成后回到本窗口按任意键继续。
echo   （登录态会保存在独立配置目录里，只需登录一次）
echo ========================================================
pause >nul

echo.
cd /d "%ROOT%\crawler"
"%PY%" -m app.tools.bootstrap
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" (
  echo [√] 接入完成，采集已开始。
) else (
  echo [!] 有平台未接入成功，请按上面的提示处理。
)
echo.
pause
exit /b %RC%

REM ---------- 子过程：检测调试端口 ----------
:check_port
set "PORT_OPEN=0"
curl -s -m 2 "http://127.0.0.1:%PORT%/json/version" >nul 2>&1
if not errorlevel 1 set "PORT_OPEN=1"
exit /b
