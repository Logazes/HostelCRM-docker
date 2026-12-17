import os
from pathlib import Path

import sqlalchemy as sql
from sqlalchemy.orm import DeclarativeBase, sessionmaker


def _build_db_url():
    """Return SQLAlchemy database URL from environment, defaulting to local SQLite."""
    explicit_url = os.environ.get("HOSTELCRM_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if explicit_url:
        if explicit_url.startswith("postgres://"):
            return explicit_url.replace("postgres://", "postgresql+psycopg://", 1)
        if explicit_url.startswith("postgresql://"):
            return explicit_url.replace("postgresql://", "postgresql+psycopg://", 1)
        return explicit_url

    pg_host = os.environ.get("POSTGRES_HOST")
    pg_db = os.environ.get("POSTGRES_DB")
    if pg_host or pg_db:
        return sql.URL.create(
            "postgresql+psycopg",
            username=os.environ.get("POSTGRES_USER", "hostel"),
            password=os.environ.get("POSTGRES_PASSWORD", "hostel"),
            host=pg_host or "db",
            port=int(os.environ.get("POSTGRES_PORT", "5432")),
            database=pg_db or "hostelcrm",
        )

    user_home = Path.home()
    app_folder = user_home / ".HostelCRM"
    app_folder.mkdir(parents=True, exist_ok=True)
    db_path = Path(os.environ.get("HOSTELCRM_DB_PATH", app_folder / "database.db"))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return sql.URL.create("sqlite", database=str(db_path.resolve()))


DB_URL = _build_db_url()
_is_sqlite = (isinstance(DB_URL, str) and DB_URL.startswith("sqlite")) or (
    isinstance(DB_URL, sql.URL) and DB_URL.drivername.startswith("sqlite")
)

engine = sql.create_engine(DB_URL, echo=False, pool_pre_ping=not _is_sqlite)
Session = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass
