@echo off
chcp 65001 >nul
setlocal EnableExtensions

REM ============================================================
REM  Stop hot-rank processes.
REM    - closes the three console windows by title
REM    - kills whatever is listening on 8080 / 5173
REM    - does NOT kill Chrome (you may be using it); pass -chrome to kill the
REM      debug instance started by start-all.bat
REM  Pure ASCII on purpose.
REM ============================================================

echo.
echo ==== hot-rank: stopping ====
echo.

taskkill /FI "WINDOWTITLE eq hot-rank-server*"  /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq hot-rank-web*"     /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq hot-rank-crawler*" /T /F >nul 2>&1

for %%P in (8080 5173) do (
  for /f "tokens=5" %%A in ('netstat -ano ^| findstr ":%%P " ^| findstr LISTENING') do (
    echo [kill] port %%P  pid %%A
    taskkill /PID %%A /T /F >nul 2>&1
  )
)

if /i "%~1"=="-chrome" (
  echo [kill] chrome debug instance
  taskkill /FI "WINDOWTITLE eq Chrome*" /T /F >nul 2>&1
)

echo.
echo ==== stopped ====
echo   (Chrome on port 9222 is left running unless you passed -chrome)
echo.
pause
