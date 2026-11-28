"""AlumniMeet AI — FastAPI application factory."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .core.config import settings
from .core.errors import register_error_handlers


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

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"]
        + ([settings.frontend_url] if settings.frontend_url else []),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_error_handlers(app)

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

    @app.get("/api/health")
    def health():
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
        return {"status": "ok" if db_status == "ok" else "degraded",
                "database": db_status, "ai": ai_status,
                "app": settings.app_name}

    @app.get("/")
    def root():
        return {"app": settings.app_name, "docs": "/api/docs"}

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
