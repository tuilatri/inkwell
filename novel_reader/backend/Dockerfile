FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

# Build context is novel_reader/backend — .env lives outside it and is never copied.
COPY pyproject.toml ./
COPY alembic.ini ./
COPY app ./app
RUN pip install --no-cache-dir .

EXPOSE 8000
# Migrations run on boot so a brand-new database gets its tables; failing here
# exits the container instead of serving a schema-less app. URL comes from
# app settings (alembic/env.py), i.e. the env compose injects.
CMD ["sh", "-c", "alembic upgrade head && exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000"]
