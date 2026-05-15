@echo off
setlocal
set "ALTIMIT_SITE_PORT=8788"
cd /d "%~dp0"
"C:\Python\python.exe" "altimit_preview_server.py"
