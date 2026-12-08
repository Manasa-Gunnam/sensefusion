@echo off
REM Runs SenseFusion fullstack production server on http://localhost:8000
cd /d "%~dp0backend"
call venv\Scripts\activate.bat
echo Starting SenseFusion Unified Fullstack Server at http://localhost:8000 ...
uvicorn main:app --host 0.0.0.0 --port 8000
