from pathlib import Path
import sqlite3

BASE_DIR = Path(__file__).resolve().parent # получаем папку в которой лежит скрипт

DB_PATH = BASE_DIR / "temp_db.sqlite"# путь до бл и до скрипта
sql_scripts_path = BASE_DIR / "backend/text_files/laba1.sql"

# подключаемся к бд
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

with open(sql_scripts_path, "r", encoding="utf-8") as file:
    sql_scripts = file.read()

cursor.executescript(sql_scripts)
conn.commit()
conn.close()

print("> done")