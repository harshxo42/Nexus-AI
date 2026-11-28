#!/bin/sh
set -eu

echo "[Nexus AI] Running database migrations..."
if [ ! -f "/app/alembic.ini" ]; then
    echo "[Nexus AI Error] /app/alembic.ini not found. Refusing to start." >&2
    exit 1
fi

alembic upgrade head

echo "[Nexus AI] Starting Uvicorn server on port 8000..."
exec uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
