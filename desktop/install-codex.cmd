@echo off
setlocal DisableDelayedExpansion
"%~dp0app\runtime\python.exe" -B -X utf8 "%~dp0app\install_codex.py"
set "rc=%errorlevel%"
if not "%~1"=="--no-pause" pause
exit /b %rc%
