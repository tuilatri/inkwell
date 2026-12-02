# T-008 — Zero-dependency Docker first run

Spec: runbook in `drafts/DOCKER-RUNBOOK.md` · Labels: docker, onboarding, feature
Status: done (verified 2026-12-02) · Plan: `drafts/plans/120226_3_draft/`

## Why
A fresh clone could not start with Docker alone: `.env.docker` was mandatory (compose
aborted when the gitignored file was missing), the backend image had no `alembic.ini`
so tables were never created, and there was no Postgres for users without one.

## What
- `backend/Dockerfile`: copy `alembic.ini`, CMD runs `alembic upgrade head` before uvicorn.
- `docker-compose.yml`: `env_file` entries with `.env` required, `.env.docker` `required: false`.
- `docker-compose.firstrun.yml`: opt-in Postgres service (`postgres:16-alpine`, volume
  `db_data`, healthcheck, `127.0.0.1:5433`) + backend overrides (container DB URL,
  `SKIP_STARTUP_SCAN=false`, `depends_on: service_healthy`).
- `docker-firstrun.bat` / `.sh` one-command wrappers; `.env.example` `POSTGRES_*`;
  README "First run on a new machine (zero-dependency)".

## Verified
- Scratch clone (no `.venv`, `node_modules`): merged stack up → db healthy, backend
  waits, `/health` 200 in 5s, SPA 200 incl. deep route, unauth 401, login 200,
  library shows the test novel, `alembic current` = `0006_manga_clean_title (head)`,
  row present in the container DB; `down -v` cleaned everything.
- Default (host DB) path unchanged: health 200, SPA 200, 401 unauth, skip-scan still on,
  `alembic current` = head.
- Gates: verify 5/5, doc-truth 13 claims, detector clean.