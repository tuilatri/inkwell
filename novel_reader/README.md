# Inkwell Novel Reader

Private, single-admin reader for `.txt` novels stored in `drafts/Novel/`.

## Layout

```
novel_reader/
├── .env.example        placeholders only — copy to .env, never commit .env
├── start.bat/start.py  one-click launcher for the dev stack (host)
├── docker-compose.yml  stack for an existing host database
├── docker-compose.firstrun.yml  + docker-firstrun.bat/.sh: zero-dependency first run
├── backend/            FastAPI + SQLAlchemy + Alembic
├── frontend/           React + Vite + TypeScript (single dark theme)
└── drafts is NOT here: content lives in ../drafts/Novel/
```

## Setup

1. `cp .env.example .env` and fill in real values. `SECRET_KEY` must be a long random string.
2. DB links: the owner supplies two empty Postgres URLs (production + test). Development and migrations use **TEST** first. Production is never contacted without explicit approval.
3. Backend (always use the project-local virtual environment):
   ```
   cd backend
   python -m venv .venv
   .\.venv\Scripts\activate          # Windows
   # source .venv/bin/activate        # macOS/Linux
   pip install -e ".[test]"
   alembic upgrade head
   uvicorn app.main:app --reload --port 8000
   ```
   `.venv/`, `.pytest_cache/` and `*.egg-info/` are gitignored. Nothing is installed globally.
4. Frontend:
   ```
   cd frontend
   npm install
   npm run dev        # http://localhost:5173, /api proxied to :8000
   ```

## One-click start (Windows)

Double-click **`start.bat`** in this folder (Windows Explorer) — it always executes via `cmd.exe`, so VS Code never opens it as a text file. `start.py` remains the logic/CLI entry (`python start.py --no-browser`). The launcher:
- checks the ports from `.env` (`BACKEND_PORT`/`FRONTEND_PORT`, on **both** IPv4 and IPv6) and required files first (clear error message, no traceback);
- starts the backend in its own console using `backend/.venv/Scripts/python.exe -m uvicorn ...` (**no** `--reload` — on Windows its reloader sends console-wide Ctrl+C and can close the tab);
- starts the frontend in its own console using `npm run dev`;
- mirrors both consoles to `logs/backend.log` and `logs/frontend.log` for post-mortem;
- **waits until both servers really answer** (backend `/health` + frontend port, on IPv4 *and* IPv6) and only then opens the browser, printing a heartbeat and `Ready in Xs` — so you never land on the page while the first scan/FTS rebuild is still running; the web app itself also retries a few times when the API is still booting;
- opens `http://localhost:$FRONTEND_PORT` in your browser (use `python start.py --no-browser` to skip);
- **restarts a server that dies unexpectedly** (max 5 times) instead of shutting everything down; only closing the launcher window / Ctrl+C stops both, with cleanup from the main thread (no orphans);
- `start.bat` **always pauses** before closing so an error message is never lost. For hot reload during development, run the uvicorn command from the Setup section by hand with `--reload`.

You can still run the two commands manually (below) — the launcher is only a convenience wrapper.

## Ports (several projects side by side)

Each checkout picks its own pair so nothing fights over `8000`/`5173`:

- `BACKEND_PORT` / `FRONTEND_PORT` in `novel_reader/.env` (defaults `8000`/`5173`, see `.env.example`). `CORS_ORIGINS` must match `FRONTEND_PORT`.
- The launcher passes the chosen ports to uvicorn, Vite (proxy target + `server.port`, `strictPort`) and the backend CORS setting, so the whole stack agrees.
- `start.bat --auto-ports` (or `python start.py --auto-ports`): keep the configured pair when free, otherwise take the next free pair and print the final URLs. Without the flag a busy port is a hard error with a hint.
- The ports actually used are written to `drafts/runtime-ports.json` (gitignored). Playwright reads it, so E2E never tests another project's server.
- Manual runs: `uvicorn app.main:app --port $BACKEND_PORT` and `npm run dev -- --port $FRONTEND_PORT` (or just set the env vars).

## First login

On startup, if `admin_users` is empty, `ADMIN_USERNAME`/`ADMIN_PASSWORD` from `.env` are seeded (hashed with argon2id). After changing the password through the web UI, the seed never runs again — env credentials are void.

## Content rules

- Source: `NOVEL_ROOT/<novel>/chapters_vi/` and `chapters_en/` (one novel, two language tabs; VI default). Manga lives in a **separate** `MANHWA_ROOT` (`../drafts/Manhwa`), same `chapters_vi/en/Ch<N>/page_*` shape; library cards show a `Novel`/`Manhwa` badge (titles are never renamed); set both roots in `.env`.
- Only `.txt` files become chapters. `_index.txt`, `*.json`, images and all other files are ignored.
- Both layouts are supported and may be mixed: flat `Chapter_001.txt`, or `Chapter 1 - Title/text.txt`.
- Text is streamed from disk. The DB holds metadata, a Postgres FTS index and reading state only.
- Broken files produce scan warnings, never a crash.

## Tests

```
cd backend && .venv/Scripts/python.exe -m pytest -q
cd frontend && npx vitest run && npm run build
node ../../scripts/verify.mjs   # 5 gates (doc-truth, skills, pytest, vitest, build)
```

Postgres-specific tests require `DATABASE_URL_TEST` to be set to a real, empty PostgreSQL database. Without it they are skipped; SQLite-backed unit tests still run.

## First run on a new machine (zero-dependency)

Fresh clone, no `.venv`, no `node_modules`, no PostgreSQL installed — **Docker is enough**:

```bash
cd novel_reader
cp .env.example .env       # fill SECRET_KEY + ADMIN_USERNAME/ADMIN_PASSWORD
docker-firstrun.bat        # or: ./docker-firstrun.sh
#   = docker compose -f docker-compose.yml -f docker-compose.firstrun.yml up -d --build
```

The stack spins up its **own Postgres** (`docker-compose.firstrun.yml`): the backend
points at it, runs `alembic upgrade head` on boot, and scans the mounted content once
(`SKIP_STARTUP_SCAN=false` in this mode). Open `http://localhost:$FRONTEND_PORT`
(ports from your `.env`). First start takes 1–3 minutes — the scan of `drafts/Novel/`
+ `drafts/Manhwa/` plus the FTS rebuild; the page retries automatically while it runs.

Things to know:
- Postgres is published on `127.0.0.1:5433` only (never the host default 5432); credentials are `POSTGRES_*` in `.env`.
- **The database lives in a Docker volume**: `docker compose -f docker-compose.yml -f docker-compose.firstrun.yml down -v` deletes it.
- Put your own novels/manga into `drafts/Novel/` and `drafts/Manhwa/` — an empty library shows the "no novels yet" state until content exists.
- Production never runs in this stack: the container DB is for local first-run/TEST only.

## Docker (existing host database)

```bash
cd novel_reader
docker compose up -d --build    # SPA on http://localhost:$FRONTEND_PORT (keep --build)
```

`docker-compose.yml` mounts `drafts/Novel/` and `drafts/Manhwa/` **read-only**, forces
`ENVIRONMENT=local` (TEST DB) inside the container, runs `alembic upgrade head` on boot,
and sets `SKIP_STARTUP_SCAN=true` — the container reuses the index built by the host run
instead of rewriting `scan_log` fingerprints (bind-mount stats never match, and a rewritten
fingerprint forces a ~2-minute rescan on your next local start). Host ports reuse the same
`.env` keys as the dev launcher — `BACKEND_PORT` → container 8000, `FRONTEND_PORT` →
container nginx 80 — so Docker and `start.bat` serve the **same URLs**.

Database URLs: `.env` is loaded, and `.env.docker` is an **optional** override for when
Postgres runs on the Docker host machine (copy `.env.docker.example`, replace `localhost`
with `host.docker.internal` in the two URL lines). If the containers should use their own
database instead, use the first-run stack above.

Gates are cross-platform via root `package.json` scripts + `scripts/gate.mjs`.
