@echo off
REM ============================================================
REM  Only launch a Chrome instance with remote debugging enabled.
REM  Useful when you want to log in without enabling tasks.
REM  Messages are printed by Python to avoid code-page issues.
REM ============================================================
setlocal EnableExtensions
title Hot Rank - Chrome with remote debugging

cd /d "%~dp0..\crawler"

if not exist ".venv\Scripts\python.exe" (
  echo [x] Python venv not found: %CD%\.venv\Scripts\python.exe
  echo   Press any key to exit ...
  pause >nul
  exit /b 1
)

".venv\Scripts\python.exe" -m app.tools.bootstrap --launch
echo.
echo   Press any key to exit ...
pause >nul
