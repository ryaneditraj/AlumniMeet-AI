"""AlumniMeet AI — FastAPI application factory."""
from __future__ import annotations

import asyncio
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from .core.config import settings
from .core.errors import register_error_handlers

# Set once the optional demo seed (and env provider bootstrap) has finished.
# Migrations always run before the app accepts traffic.
demo_ready = threading.Event()
demo_error: str | None = None


def _seed_enabled() -> bool:
    return os.environ.get("SEED_DEMO", "").lower() in {"1", "true", "yes"}


def _finish_boot() -> None:
    global demo_error
    try:
        if _seed_enabled():
            from seed.seed import main as seed_demo

            seed_demo()
        from .services.ai.bootstrap import bootstrap_providers_from_env

        bootstrap_providers_from_env()
    except Exception as exc:  # pragma: no cover - surfaced on /api/health
        demo_error = f"{type(exc).__name__}: {exc}"
        print(f"[boot] demo bootstrap failed: {demo_error}")
    finally:
        demo_ready.set()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Bootstrap database: pgserver (dev) or DATABASE_URL (prod), migrations, pgvector
    from .core.database import get_engine, init_pgvector

    init_pgvector(get_engine())
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from migrations.migrate import migrate

    applied = migrate()
    if applied:
        print(f"[migrations] applied: {applied}")

    # Seeding the showcase dataset can outlast Vercel's first-byte window, so
    # it continues after the process is listening. Tests leave SEED_DEMO unset
    # and finish bootstrap before yielding, so they never race the database.
    if _seed_enabled():
        threading.Thread(target=_finish_boot, name="demo-seed", daemon=True).start()
    else:
        _finish_boot()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="AlumniMeet AI API",
        version="1.0.0",
        description="AI-native institutional opportunity network — backend API.",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )

    origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
    for raw in [settings.frontend_url, *settings.cors_origins.split(",")]:
        origin = raw.strip().rstrip("/")
        if origin and origin not in origins:
            origins.append(origin)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_error_handlers(app)

    @app.middleware("http")
    async def hold_until_demo_ready(request, call_next):
        # Stay on this instance until its own demo campus is loaded.
        # A 503 here used to send the browser to a different empty server.
        if request.url.path not in {"/api/health", "/"} and not demo_ready.is_set():
            for _ in range(50):
                if demo_ready.is_set():
                    break
                await asyncio.sleep(0.4)
        if request.url.path not in {"/api/health", "/"} and not demo_ready.is_set():
            return JSONResponse(
                status_code=503,
                content={
                    "error": {
                        "code": "STARTING",
                        "message": "Demo data is still loading. Refresh in a few seconds.",
                    }
                },
                headers={"Retry-After": "3"},
            )
        return await call_next(request)

    # Routers
    from .modules import (admin, ai, analytics, auth, graph, introductions,
                          matching, opportunities, profiles)

    app.include_router(auth.router)
    app.include_router(profiles.router)
    app.include_router(opportunities.router)
    app.include_router(graph.router)
    app.include_router(matching.router)
    app.include_router(introductions.router)
    app.include_router(ai.router)
    app.include_router(admin.router)
    app.include_router(analytics.router)

    # Discovery feeds (students/alumni browsing + dashboard aggregation)
    from .modules import discovery

    app.include_router(discovery.router)

    def _health_body() -> dict:
        from .services.ai.service import ai_service
        from .core.database import session_scope

        db_status = "ok"
        ai_status: dict = {"mode": "unknown"}
        try:
            with session_scope() as db:
                from sqlalchemy import text as sa_text

                db.execute(sa_text("SELECT 1"))
                ai_status = ai_service.describe(db)
        except Exception as exc:  # pragma: no cover
            db_status = f"error: {exc}"
        ready = demo_ready.is_set() and demo_error is None
        status = "ok" if db_status == "ok" and ready else "starting" if not demo_ready.is_set() else "degraded"
        return {
            "status": status,
            "database": db_status,
            "ai": ai_status,
            "demo_ready": ready,
            "demo_error": demo_error,
            "app": settings.app_name,
        }

    @app.get("/api/health")
    async def health():
        # While the showcase dataset is loading, keep this response open so
        # the function stays scheduled. The first line is valid JSON; padding
        # after it is what holds the connection past the platform's first byte.
        if _seed_enabled() and not demo_ready.is_set():
            import json

            async def keepalive():
                yield json.dumps(
                    {
                        "status": "starting",
                        "database": "booting",
                        "ai": {"mode": "local"},
                        "demo_ready": False,
                        "demo_error": None,
                        "app": settings.app_name,
                    }
                ).encode() + b"\n"
                while not demo_ready.is_set():
                    await asyncio.sleep(2)
                    if not demo_ready.is_set():
                        yield b" "
                yield (json.dumps(_health_body()) + "\n").encode()
            return StreamingResponse(keepalive(), media_type="text/plain")
        return _health_body()

    @app.get("/")
    def root():
        return {"app": settings.app_name, "docs": "/api/docs"}

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
