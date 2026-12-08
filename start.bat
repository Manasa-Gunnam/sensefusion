@echo off
REM Starts backend and frontend in two windows. Run the setup steps in README first.
start "SenseFusion backend" cmd /k "cd backend && venv\Scripts\activate && uvicorn main:app --port 8000"
start "SenseFusion frontend" cmd /k "cd frontend && npm run dev"
