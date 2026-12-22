@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Suivez les instructions d'installation du README avant le premier lancement.
    pause
    exit /b 1
)
if not exist "frontend\dist\index.html" (
    call npm.cmd --prefix frontend run build
    if errorlevel 1 exit /b 1
)
echo ByMap Pro - Ouvrez http://127.0.0.1:8000 dans votre navigateur.
echo Gardez cette fenetre ouverte. Ctrl+C pour arreter.
".venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
if errorlevel 1 pause
