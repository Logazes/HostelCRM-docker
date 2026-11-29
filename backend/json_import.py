import json
from orm_function import Session, check_duplicate
import model as m
from datetime import datetime


GUEST_FIELD_MAP = {
    "FIO": "ФИО",
    "date_born": "Дата рождения",
    "seria_pasport": "Паспорт серия",
    "number_pasport": "Паспорт номер",
    "who_gave": "Кем выдан",
    "date_issue": "Дата выдачи",
    "registration": "Адрес регистрации",
    "citizenship": "Гражданство",
    "contact_phone": "телефон",
}

DATE_FIELDS = {"date_born", "date_issue"}

def request_guest(raw_quest: dict) -> dict:
        mapped = {}
        for db_field, json_key in GUEST_FIELD_MAP.items():
                val = raw_quest.get(json_key)

                if val is None or (isinstance(val, str) and not val.strip()):
                    mapped[db_field] = None

                elif db_field in DATE_FIELDS:
                    mapped[db_field] = datetime.fromisoformat(str(val).strip()).date()

                elif db_field == "seria_pasport":
                    mapped[db_field] = str(val).strip().zfill(4)

                elif db_field == "number_pasport":
                    mapped[db_field] = str(val).strip().zfill(6)

                elif db_field == 'phone':
                    mapped[db_field] = int(val).astype("Int64")

                else:
                    mapped[db_field] = str(val).strip()

        return mapped


with open('text_files/output_excel.json', 'r', encoding='utf-8') as f:
        try:
            data = json.load(f) # читаем json файл

            for item in data:
                rq = request_guest(item)
                with Session() as s:
                    check_duplicate(s, m.Guest, **rq)
                    s.commit()

        except Exception as e:
            print(e)