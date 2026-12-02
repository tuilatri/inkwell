from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import admin as admin_api
from app.api import auth as auth_api
from app.api import chapters as chapters_api
from app.api import novels as novels_api
from app.api import search as search_api
from app.core.config import get_settings
from app.core.security import seed_admin_from_env
from app.db.session import AsyncSessionLocal
from app.services.scanner import scan_all
from app.services.search_index import rebuild_search_index

log = logging.getLogger("novel_reader")
# uvicorn only configures its own loggers; without a handler this logger's INFO
# lines vanish (the "startup scan skipped" line was invisible in docker logs).
_handler = logging.StreamHandler()
_handler.setFormatter(logging.Formatter("%(levelname)s:%(name)s:%(message)s"))
log.setLevel(logging.INFO)
log.addHandler(_handler)
log.propagate = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.validate_required()
    async with AsyncSessionLocal() as session:
        try:
            await seed_admin_from_env(
                session, settings.admin_username, settings.admin_password
            )
            if settings.skip_startup_scan:
                # Container/dev mode: the index was built elsewhere and already
                # lives in the DB; rescanning here would only rewrite fingerprints
                # (bind-mount stats differ) and invalidate the other environment.
                log.info("startup scan skipped (skip_startup_scan); existing index reused")
            else:
                result = await scan_all(settings.novel_root, settings.manhwa_root, session)
                indexed = await rebuild_search_index(session) if not result.skipped else 0
                log.info(
                    "startup scan: novels=%s chapters=%s warnings=%s indexed=%s",
                    result.novels, result.chapters, len(result.warnings), indexed,
                )
        except Exception:
            log.exception("startup scan failed; the app will still start")
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store, private"
        return response

    @app.get("/health", tags=["meta"])
    async def health() -> dict[str, str]:
        """Unauthenticated liveness probe for monitors and the launcher."""
        return {"status": "ok"}

    for router in (
        auth_api.router,
        novels_api.router,
        chapters_api.router,
        search_api.router,
        admin_api.router,
    ):
        app.include_router(router)
    return app


app = create_app()
