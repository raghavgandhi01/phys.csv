@echo off
cd /d "%~dp0"
title PhysiGen Tunnel
echo Starting ngrok tunnel on port 8765...
echo Your public URL will appear below. Update VITE_API_URL in Vercel with it.
echo.
"C:\Users\ragha\AppData\Local\Microsoft\WinGet\Packages\Ngrok.Ngrok_Microsoft.Winget.Source_8wekyb3d8bbwe\ngrok.exe" http 8765
pause
