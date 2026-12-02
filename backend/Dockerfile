# MarwanaOS Connected backend — local development image.
# NOT a production image. No secrets are baked in; configuration comes
# from environment variables / .env at runtime.
FROM python:3.13-slim

WORKDIR /srv/backend

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Default: SQLite dev database inside the container. Override
# MARWANA_DATABASE_URL to point at the compose Postgres service.
ENV MARWANA_DATABASE_URL=sqlite:////data/marwanaos_dev.db \
    MARWANA_DEV_MODE=true \
    MARWANA_REGISTRATION_ENABLED=true

EXPOSE 8000

# Apply migrations then serve. For production-like deployments run
# `alembic upgrade head` as a separate init step instead.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
