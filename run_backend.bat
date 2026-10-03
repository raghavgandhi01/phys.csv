@echo off
cd /d "%~dp0"
title PhysiGen Backend
echo Starting PhysiGen backend on port 8765...
python -m uvicorn backend.app:app --host 0.0.0.0 --port 8765 --reload
pause
