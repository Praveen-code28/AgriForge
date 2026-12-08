import logging
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

SQLITE_FALLBACK_URL = "sqlite:///./agriforge.db"


def _build_engine(database_url: str) -> Engine:
    if _database_backend(database_url) == "sqlite":
        return create_engine(database_url, connect_args={"check_same_thread": False})

    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={"connect_timeout": settings.DB_CONNECT_TIMEOUT_SECONDS},
    )


def _database_backend(database_url: str) -> str:
    """Return the SQLAlchemy backend name, ignoring the driver suffix.

    ``Settings`` normalizes PostgreSQL URLs to ``postgresql+psycopg2://...``, so
    a plain ``startswith("postgresql://")`` check would miss them and silently
    fall through to SQLite. ``make_url`` handles bare and explicit-driver forms.
    """
    return make_url(database_url).get_backend_name()


def _create_engine() -> Engine:
    """Create the SQLAlchemy engine.

    PostgreSQL is the supported production database. For local development the
    app can fall back to SQLite when PostgreSQL is unreachable, but only when
    ``ALLOW_SQLITE_FALLBACK`` is enabled (default). Docker/production sets it to
    false so a database outage surfaces immediately instead of silently writing
    user data to a throw-away SQLite file.
    """
    database_url = settings.DATABASE_URL
    backend = _database_backend(database_url)

    if backend == "postgresql":
        engine = None
        try:
            engine = _build_engine(database_url)
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return engine
        except Exception as exc:  # pragma: no cover - depends on local services
            if engine is not None:
                engine.dispose()
            if not settings.ALLOW_SQLITE_FALLBACK:
                raise RuntimeError(
                    "PostgreSQL is unreachable and ALLOW_SQLITE_FALLBACK is disabled. "
                    "Check DATABASE_URL and that the database is running."
                ) from exc
            logger.warning(
                "PostgreSQL unavailable; falling back to SQLite for local development: %s",
                exc,
            )

    if backend == "sqlite":
        return _build_engine(database_url)

    return _build_engine(SQLITE_FALLBACK_URL)


engine = _create_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def is_sqlite() -> bool:
    return engine.url.get_backend_name() == "sqlite"


def init_db() -> None:
    """Create tables for the local SQLite fallback only.

    PostgreSQL schemas are owned by Alembic. Calling ``create_all`` on
    PostgreSQL at import/startup time would race with ``alembic upgrade head``
    and make the first migration fail with "relation already exists".
    """
    if not is_sqlite():
        logger.info("Database schema is managed by Alembic; skipping create_all().")
        return

    from backend.app.models import Base

    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
