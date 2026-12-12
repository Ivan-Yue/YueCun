@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 goto setup_error
)
".venv\Scripts\python.exe" -c "import feedparser, bs4, markdownify, markdown_it, webview, playwright, faster_whisper" >nul 2>&1
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install --no-deps -r requirements-win64.lock
    if errorlevel 1 goto setup_error
)
start "" ".venv\Scripts\pythonw.exe" app.py
exit /b

:setup_error
echo Setup failed. Check that Python 3.12 x64 is installed and that pip can access the network.
pause
exit /b 1
