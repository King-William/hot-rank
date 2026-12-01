@echo off
REM ============================================================
REM  One-click onboarding for Douyin / Xiaohongshu collectors.
REM
REM  IMPORTANT: keep this file pure ASCII.
REM  On Chinese Windows, cmd reads .bat in the OEM code page (GBK),
REM  so UTF-8 Chinese text corrupts following escape chars (^),
REM  which breaks lines like  "echo a -> b".
REM  All user-facing messages are printed by Python instead.
REM ============================================================
setlocal EnableExtensions
title Hot Rank - Douyin / Xiaohongshu Onboarding

cd /d "%~dp0..\crawler"

if not exist ".venv\Scripts\python.exe" (
  echo [x] Python venv not found:
  echo     %CD%\.venv\Scripts\python.exe
  echo.
  echo     Set it up first ^(see README section 3^):
  echo       python -m venv .venv
  echo       .venv\Scripts\python.exe -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
  echo.
  echo   Press any key to exit ...
  pause >nul
  exit /b 1
)

REM ---- Step 1: make sure Chrome with remote debugging is up ----
".venv\Scripts\python.exe" -m app.tools.bootstrap --launch
if errorlevel 1 (
  echo.
  echo   Press any key to exit ...
  pause >nul
  exit /b 1
)

REM ---- Step 2: wait for manual login ----
echo.
echo   After you have logged in to BOTH platforms, press any key to continue ...
pause >nul

REM ---- Step 3: verify login, enable tasks, run first crawl ----
echo.
".venv\Scripts\python.exe" -m app.tools.bootstrap
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" (
  echo [OK] Onboarding finished. Collection has started.
  echo      Open http://localhost:5173/rank and switch the platform filter.
  echo      Keep the debugging Chrome window open while collecting.
) else (
  echo [!] Not all platforms are ready. Check the messages above.
)
echo.
echo   Press any key to exit ...
pause >nul
exit /b %RC%
