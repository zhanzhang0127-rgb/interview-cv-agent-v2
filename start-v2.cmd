@echo off
rem Resume helper V2: runs at http://127.0.0.1:5056
cd /d "%~dp0"
set "PY=D:\PSP303-Lab\cv\work\ai-agent-cv-platform-main\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
start "" cmd /c "timeout /t 2 >nul & start http://127.0.0.1:5056/"
"%PY%" app.py
