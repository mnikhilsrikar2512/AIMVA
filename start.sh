#!/bin/bash
# Start AIMVA: FastAPI backend on :8000 and Vite dev server on :5173.
cd "$(dirname "$0")"
export PATH="$HOME/.local/node/bin:$PATH"
# Bring the database schema up to date first; stop here if a migration fails.
(cd backend && .venv/bin/python scripts/db.py migrate) || { echo "Database migration failed: see above." >&2; exit 1; }
(cd backend && .venv/bin/uvicorn app.main:app --port 8000 --reload --reload-dir app --timeout-graceful-shutdown 3) &
BACK=$!
trap 'kill $BACK 2>/dev/null' EXIT
cd frontend && npm run dev
