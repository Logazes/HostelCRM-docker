import os
from pathlib import Path

import sqlalchemy as sql
from sqlalchemy.orm import DeclarativeBase, sessionmaker

USER_HOME = Path.home()
app_folder = USER_HOME / ".HostelCRM"
app_folder.mkdir(parents=True, exist_ok=True)

DB_PATH = Path(os.environ.get("HOSTELCRM_DB_PATH", app_folder / "database.db"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
DB_URL = sql.URL.create("sqlite", database=str(DB_PATH.resolve()))

engine = sql.create_engine(DB_URL, echo=False)
Session = sessionmaker(bind=engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass


