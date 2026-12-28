"""Database engine / session management.

SQLite ships with foreign-key enforcement OFF by default; it is enabled
explicitly on every connection via a pragma event listener.
"""

from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from aip import config
from aip.logging_config import get_logger

logger = get_logger("aip.db")

_engine = None
_SessionFactory: sessionmaker[Session] | None = None
_initialized_for_url: str | None = None


def get_engine():
    global _engine
    if _engine is None:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(config.database_url(), future=True)

        @event.listens_for(_engine, "connect")
        def _enable_sqlite_fk(dbapi_connection, _record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
            dbapi_connection.commit()

    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _SessionFactory
    if _SessionFactory is None:
        _SessionFactory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _SessionFactory


def init_db() -> None:
    """Create all tables if they do not exist, then apply safe migrations.

    Migrations are additive only (nullable columns); existing data is
    never deleted or rewritten. The database file is never recreated.
    Idempotent per database URL: repeated calls for the same database
    are cheap no-ops (avoids re-inspecting schema on every page load),
    while a different database URL always initializes its own schema.
    """
    global _initialized_for_url
    url = config.database_url()
    if _initialized_for_url == url:
        return
    from aip import models  # noqa: F401  (registers mappers)

    engine = get_engine()
    models.Base.metadata.create_all(bind=engine)
    _apply_additive_migrations(engine)
    _initialized_for_url = url
    logger.info("db.initialized")


def _apply_additive_migrations(engine) -> None:
    """Add missing nullable columns without touching existing rows."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    if "references" not in inspector.get_table_names():
        return
    columns = {col["name"] for col in inspector.get_columns("references")}
    if "page_number" not in columns:
        with engine.begin() as conn:
            # "references" is a reserved SQL keyword; quote the identifier.
            conn.execute(
                text('ALTER TABLE "references" ADD COLUMN page_number INTEGER')
            )
