# ── Multi-Stage Production Dockerfile ─────────────────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --user -r /app/requirements.txt

# ── Final Runtime Image ───────────────────────────────────────────────────────
FROM python:3.12-slim AS runner

WORKDIR /app

# Install minimal runtime dependencies (curl for healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create dedicated non-root system user and group
RUN addgroup --system --gid 10001 nexusgroup && \
    adduser --system --uid 10001 --gid 10001 --no-create-home nexususer

# Copy installed Python packages from builder
COPY --from=builder --chown=nexususer:nexusgroup /root/.local /home/nexususer/.local

# Ensure user site-packages and binaries are on Python's path regardless of HOME
ENV PYTHONUSERBASE=/home/nexususer/.local
ENV PATH=/home/nexususer/.local/bin:$PATH
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Copy backend source code and Alembic migration config
COPY backend /app/backend
COPY alembic.ini /app/alembic.ini
COPY backend/entrypoint.sh /app/entrypoint.sh

RUN sed -i 's/\r$//' /app/entrypoint.sh && \
    chmod +x /app/entrypoint.sh && \
    chown -R nexususer:nexusgroup /app

USER nexususer

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

ENTRYPOINT ["/app/entrypoint.sh"]
