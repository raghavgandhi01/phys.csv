@echo off
cd /d "%~dp0"
start "Backend" cmd /k "cd /d "%~dp0" && python -m uvicorn backend.app:app --host 0.0.0.0 --port 8765 --reload"
timeout /t 3 /nobreak >nul
start "Frontend" cmd /k "cd /d "%~dp0frontend" && node node_modules\vite\bin\vite.js --port 3000"
echo Backend: http://localhost:8765
echo Frontend: http://localhost:3000
timeout /t 5 /nobreak >nul
start http://localhost:3000
