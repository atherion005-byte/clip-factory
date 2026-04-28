@echo off
setlocal
cd /d %~dp0
echo Starting ClipFactory Backend (v2)...
start "ClipFactory API" .venv\Scripts\python.exe src\api\app.py
echo Starting UI...
start "" ui\index.html
echo ClipFactory is running!
echo   API: http://localhost:5000
echo   UI:  ui\index.html (opened in browser)
pause
