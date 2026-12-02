# T-007 — Close the startup window (launcher / Docker / frontend)

Spec: SPEC-manga-reader pattern · Labels: bugfix, launcher, docker, frontend
Status: doing (rename to done- after green verification)
Plan: `drafts/plans/120226_2_draft/`

## Why
After a Docker run, the next local launch rescans everything (~2 min). During
that window uvicorn is not listening, so Vite's `/api` proxy answers 500 and the
UI shows "Không tải được dữ liệu: ApiError: Internal Server Error"; the launcher
also opens the browser right into that window.

## What
- Q1 `SKIP_STARTUP_SCAN` + `MANHWA_ROOT` mount so the container never rewrites
  `scan_log` fingerprints (`007f…` in KNOWN_TRAPS #19).
- Q2 launcher waits for `/health` + frontend port before opening the browser.
- Q3 `apiFetch` retries 5xx / network errors on GET-style calls.

## Done when
- [ ] Docker `up` adds no `scan_log` rows (max id unchanged), `/health` 200, `/api/novels` 401
- [ ] launcher smoke prints "Ready in Xs" and only then opens the browser
- [ ] vitest client tests + all gates green