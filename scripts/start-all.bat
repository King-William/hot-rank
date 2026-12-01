@echo off
chcp 65001 >nul
setlocal EnableExtensions

REM ============================================================
REM  Start all hot-rank processes in separate windows:
REM    1) server  (Spring Boot, :8080)
REM    2) web     (Vite dev,   :5173)
REM    3) crawler (scheduler, needs MySQL + Chrome :9222 for douyin/xhs)
REM    4) Chrome with --remote-debugging-port=9222 (for douyin / xhs login)
REM  Each window stays open, close it to stop that process.
REM  Note: keep this file pure ASCII, Chinese text must come from Python.
REM ============================================================

set "ROOT=%~dp0.."
set "JAVA_HOME=F:\workspace\java\jdk-21.0.1"
set "MVN=F:\workspace\java\apache-maven-3.9.6\bin\mvn.cmd"
set "PY=%ROOT%\crawler\.venv\Scripts\python.exe"

echo.
echo ==== hot-rank: starting all processes ====
echo.

if not exist "%PY%" (
  echo [x] python venv not found: %PY%
  pause
  exit /b 1
)

echo [1/4] server  ^(spring-boot:run, :8080^)
start "hot-rank-server" cmd /k "set JAVA_HOME=%JAVA_HOME%&& cd /d %ROOT%server && "%MVN%" -o spring-boot:run"

echo [2/4] web     ^(vite dev, :5173^)
start "hot-rank-web" cmd /k "cd /d %ROOT%web && npm run dev"

echo [3/4] crawler ^(scheduler^)
start "hot-rank-crawler" cmd /k "cd /d %ROOT%crawler && "%PY%" -m app.main"

echo [4/4] chrome  ^(debug port 9222^)
cd /d "%ROOT%crawler"
"%PY%" -m app.tools.bootstrap --launch

echo.
echo ==== done ====
echo   web:     http://localhost:5173
echo   api:     http://localhost:8080
echo   If douyin / xiaohongshu tasks log LOGIN_REQUIRED,
echo   scan the QR code in the Chrome window, then run:
echo     cd crawler
echo     .venv\Scripts\python.exe -m app.tools.bootstrap
echo.
pause
