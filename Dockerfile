FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MYD_ENV=production \
    MYD_STORAGE_ROOT=/var/lib/myd-core/objects

WORKDIR /app

RUN groupadd --system --gid 10001 myd && \
    useradd --system --uid 10001 --gid myd --home-dir /app myd && \
    mkdir -p /var/lib/myd-core/objects && \
    chown -R myd:myd /var/lib/myd-core

COPY pyproject.toml README.md LICENSE alembic.ini ./
COPY src ./src
COPY migrations ./migrations

RUN pip install ".[postgres]"

USER myd

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn myd_core.app:app --host 0.0.0.0 --port 8000"]
