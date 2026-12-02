# Inkwell Novel Reader

Private, single-admin reader for `.txt` novels stored in `drafts/Novel/`.

## Layout

```
novel_reader/
├── .env.example      placeholders only — copy to .env, never commit .env
├── backend/          FastAPI + SQLAlchemy + Alembic
├── frontend/         React + Vite + TypeScript (single dark theme)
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
- checks ports `8000`/`5173` and required files first (clear error message, no traceback);
- starts the backend in its own console using `backend/.venv/Scripts/python.exe -m uvicorn ...` (**no** `--reload` — on Windows its reloader sends console-wide Ctrl+C and can close the tab);
- starts the frontend in its own console using `npm run dev`;
- mirrors both consoles to `logs/backend.log` and `logs/frontend.log` for post-mortem;
- **waits until both servers really answer** (backend `/health` + frontend port, on IPv4 *and* IPv6) and only then opens the browser, printing a heartbeat and `Ready in Xs` — so you never land on the page while the first scan/FTS rebuild is still running; the web app itself also retries a few times when the API is still booting;
- opens `http://localhost:5173` in your browser (use `python start.py --no-browser` to skip);
- **restarts a server that dies unexpectedly** (max 5 times) instead of shutting everything down; only closing the launcher window / Ctrl+C stops both, with cleanup from the main thread (no orphans);
- `start.bat` **always pauses** before closing so an error message is never lost. For hot reload during development, run the uvicorn command manually (below) with `--reload`.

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

- Source: `NOVEL_ROOT/<novel>/chapters_vi/` and `chapters_en/` (one novel, two language tabs; VI default). Manga lives in a **separate** `MANHWA_ROOT` (`../drafts/Manhwa`), same `chapters_vi/en/Ch<N>/page_*` shape, with a ` (manga)` display suffix; set both roots in `.env`.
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

## Docker (single command)

```bash
cd novel_reader
# one-time: let the backend container reach Postgres on the host
copy .env .env.docker    # then replace localhost -> host.docker.internal in the two DB URLs
docker compose up -d --build    # SPA on http://localhost:$FRONTEND_PORT (keep --build)
```

`docker-compose.yml` loads `.env` then `.env.docker` (gitignored overrides — see
`.env.docker.example`), mounts `drafts/Novel/` **read-only**, and forces
`ENVIRONMENT=local` (TEST DB) inside the container. Host ports reuse the same
`.env` keys as the dev launcher — `BACKEND_PORT` → container 8000,
`FRONTEND_PORT` → container nginx 80 — so Docker and `start.bat` serve the **same
URLs** (default `:8000`/`:5173`); `CORS_ORIGINS` is derived from `FRONTEND_PORT`
inside compose. On Windows/Docker Desktop the bind-mounted first scan can take
~90 s; later starts use the mtime fingerprint.
Gates are cross-platform via root `package.json` scripts + `scripts/gate.mjs`.
