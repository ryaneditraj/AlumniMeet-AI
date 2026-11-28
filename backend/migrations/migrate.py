"""Minimal versioned migration runner: applies backend/migrations/*.sql in order,
tracking applied files in schema_migrations. Idempotent."""
from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_engine, init_pgvector  # noqa: E402

MIGRATIONS_DIR = Path(__file__).resolve().parent


def migrate() -> list[str]:
    engine = get_engine()
    init_pgvector(engine)
    applied: list[str] = []
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    filename text PRIMARY KEY,
                    applied_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )
        )
        done = {
            r[0]
            for r in conn.execute(text("SELECT filename FROM schema_migrations")).fetchall()
        }
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if path.name in done:
                continue
            conn.execute(text(path.read_text()))
            conn.execute(
                text("INSERT INTO schema_migrations (filename) VALUES (:f)"),
                {"f": path.name},
            )
            applied.append(path.name)
    return applied


if __name__ == "__main__":
    result = migrate()
    print("Applied:", result or "none (already up to date)")
