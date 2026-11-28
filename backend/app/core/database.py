"""Database engine bootstrap.

Uses a real PostgreSQL server (with pgvector) via the PyPI `pgserver` package
when DATABASE_URL is not provided, so the full stack runs in environments where
system packages cannot be installed. Production deployments set DATABASE_URL to
a managed PostgreSQL instance instead.
"""
from __future__ import annotations

import os
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from .config import settings

Base = declarative_base()

_engine: Engine | None = None
_pg_server = None
_lock = threading.Lock()


def _build_engine() -> Engine:
    global _pg_server
    url = settings.database_url
    if url:
        return create_engine(url, pool_pre_ping=True, future=True)

    import pgserver  # local PostgreSQL 16 + pgvector, no system install needed

    # Vercel denies prctl(PR_SET_PDEATHSIG). Postgres aborts without this shim.
    shim = Path(__file__).resolve().parents[2] / "prctl_shim.so"
    if shim.is_file():
        current = os.environ.get("LD_PRELOAD", "")
        shim_path = str(shim)
        if shim_path not in current.split(":"):
            os.environ["LD_PRELOAD"] = shim_path if not current else f"{shim_path}:{current}"

    data_dir = settings.pg_data_dir
    Path(data_dir).parent.mkdir(parents=True, exist_ok=True)
    _pg_server = pgserver.get_server(data_dir)
    uri = _pg_server.get_uri()  # postgresql://postgres:@/postgres?host=<datadir>
    return create_engine(uri, pool_pre_ping=True, future=True)


def get_engine() -> Engine:
    global _engine
    with _lock:
        if _engine is None:
            _engine = _build_engine()
    return _engine


def init_pgvector(engine: Engine | None = None) -> None:
    eng = engine or get_engine()
    with eng.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Transactional scope around API/service operations."""
    session = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Generator[Session, None, None]:
    session = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
