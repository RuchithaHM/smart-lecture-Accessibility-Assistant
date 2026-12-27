"""SQLAlchemy database engine, session factory, and initialization helpers."""

from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    future=True,
    pool_pre_ping=True,
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record):
    if DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    """Yield a database session and close it safely."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _apply_safe_migrations() -> None:
    """Safely add new columns to existing SQLite databases without losing user data."""
    if not DATABASE_URL.startswith("sqlite"):
        return
    with engine.begin() as conn:
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(topics)").fetchall()}
        if "module_id" not in cols:
            conn.exec_driver_sql("ALTER TABLE topics ADD COLUMN module_id INTEGER REFERENCES course_modules(id) ON DELETE SET NULL")
        if "order_index" not in cols:
            conn.exec_driver_sql("ALTER TABLE topics ADD COLUMN order_index INTEGER NOT NULL DEFAULT 0")
        if "page_start" not in cols:
            conn.exec_driver_sql("ALTER TABLE topics ADD COLUMN page_start INTEGER")
        if "page_end" not in cols:
            conn.exec_driver_sql("ALTER TABLE topics ADD COLUMN page_end INTEGER")


def init_db() -> None:
    """Create all database tables, apply safe migrations, and seed gamification catalog."""
    from backend import models  # noqa: F401
    from backend.services.gamification_service import seed_gamification_catalog

    Base.metadata.create_all(bind=engine)
    _apply_safe_migrations()
    db = SessionLocal()
    try:
        seed_gamification_catalog(db)
    finally:
        db.close()
