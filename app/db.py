"""Database engine + session factory.

Single source of truth for DB connection. The DATABASE_URL setting picks
SQLite (dev) or Postgres (prod). The engine factory is the *only* place that
interprets the URL — models never touch it.

We use SQLModel (Pydantic + SQLAlchemy) so the same declarative models work
on both engines. Async session is used in request handlers; sync code paths
(useful for scripts and tests) can call `get_sync_engine()`.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

from app.settings import get_settings

if TYPE_CHECKING:
    pass

# Eagerly import all models so SQLModel.metadata.create_all sees them.
# Importing the package guarantees every module-level model class registers.
from app.models import story as _story  # noqa: F401
from app.models import card as _card  # noqa: F401
from app.models import item as _item  # noqa: F401


def _build_engine() -> Engine:
    settings = get_settings()
    url = settings.database_url

    connect_args: dict = {}
    if settings.is_sqlite:
        # SQLite needs this for FK enforcement and to allow sharing across
        # threads (FastAPI's threadpool). Echo is off in dev unless asked.
        connect_args["check_same_thread"] = False

    engine = create_engine(
        url,
        echo=False,
        connect_args=connect_args,
        # `future=True` is the default in SQLAlchemy 2.x; kept explicit for clarity.
        future=True,
    )

    if settings.is_sqlite:
        # Enforce FK constraints on SQLite (off by default, unlike Postgres).
        @event.listens_for(Engine, "connect")
        def _set_sqlite_pragma(dbapi_conn, _conn_record):  # noqa: ANN001
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


# Process-level singletons. The engine is cheap to keep around; sessions are not.
_engine: Engine | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = _build_engine()
    return _engine


def reset_engine() -> None:
    """Drop the cached engine. Used by tests when the DB URL changes between runs."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None


def init_db() -> None:
    """Create all tables. Called from FastAPI startup.

    Acceptable for SQLite and a fresh Postgres database. For an existing
    Postgres database with migrations, swap this for Alembic — out of scope
    for v1 per spec.
    """
    from sqlmodel import SQLModel as _SQLModel

    engine = get_engine()
    _SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    """FastAPI dependency. Yields a session, commits on success, rolls back on error."""
    engine = get_engine()
    with Session(engine) as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
