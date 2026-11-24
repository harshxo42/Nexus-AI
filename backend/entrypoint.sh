#!/bin/sh
set -e

echo "[Nexus AI] Checking database migrations..."
if [ -f "/app/alembic.ini" ]; then
    alembic upgrade head || echo "[Nexus AI Warning] Database migration deferred or failed, continuing..."
fi

echo "[Nexus AI] Starting Uvicorn server on port 8000..."
exec uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
