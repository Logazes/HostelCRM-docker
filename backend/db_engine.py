import sqlalchemy as sql
from  sqlalchemy.orm import DeclarativeBase, sessionmaker
from pathlib import Path

USER_HOME  = Path.home() # получаем путь до папки пользователя
app_folder = USER_HOME / ".HostelCRM" # логически создаем  скрытую (.) папку, где хранится бд
app_folder.mkdir(
    parents=True, # создает родительские директории
    exist_ok=True # если директория уже есть, то пропуск
) # физически создаем папку

DB_PATH = app_folder / "database.db" # полный путь до БД
DB_URL = f"sqlite:///{DB_PATH}" # создаем URL путь

engine = sql.create_engine(DB_URL, echo=True)
Session = sessionmaker(engine)

class Base(DeclarativeBase):
    pass


