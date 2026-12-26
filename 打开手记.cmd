@echo off
setlocal
set "runner="
where.exe pyw.exe >nul 2>&1
if not errorlevel 1 set "runner=pyw.exe -3"
where.exe pythonw.exe >nul 2>&1
if not errorlevel 1 set "runner=pythonw.exe"
if defined runner start "" %runner% -B "%~dp0start.pyw" %*
if defined runner exit /b 0
chcp 65001 >nul
echo 未找到 Python。请安装 Python 3.10 或更高版本和 markdown-it-py。
pause
exit /b 1
