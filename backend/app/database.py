"""SQLAlchemy 2.0 engine, session management, and database initialization."""

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Base declarative class for all SQLAlchemy ORM models."""


def _ensure_sqlite_dir(database_url: str) -> None:
    """Create parent directory for SQLite file URLs if it does not exist."""
    if database_url.startswith("sqlite:///") and not database_url.endswith(":memory:"):
        db_path = Path(database_url.replace("sqlite:///", "", 1))
        db_path.parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy engine."""
    url = database_url or get_settings().database_url
    _ensure_sqlite_dir(url)

    connect_args: dict[str, object] = {}
    if url.startswith("sqlite"):
        # Required when sharing SQLite connections across FastAPI threadpool workers
        connect_args["check_same_thread"] = False

    engine = create_engine(url, connect_args=connect_args, future=True)

    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


engine = create_db_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)


def init_db(target_engine: Engine | None = None) -> None:
    """Create all database tables if they do not already exist."""
    # Import models so SQLAlchemy metadata is populated before create_all
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)


def check_db_health(db: Session) -> bool:
    """Verify database connectivity with a lightweight query."""
    db.execute(text("SELECT 1"))
    return True


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session and ensures cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
