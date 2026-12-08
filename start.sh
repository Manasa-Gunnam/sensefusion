#!/usr/bin/env bash
# Starts backend (port 8000) and frontend (port 5173). Complete the README setup first.
cd "$(dirname "$0")"
(cd backend && { [ -f venv/bin/activate ] && . venv/bin/activate; uvicorn main:app --port 8000; }) &
BACK=$!
trap "kill $BACK 2>/dev/null" EXIT
cd frontend && npm run dev
