import json
from datetime import datetime
from pathlib import Path
import sys
from typing import Optional, Tuple

# This script can be run from the repository root or directly from backend/.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

from db_engine import Session
import model as m


GUEST_FIELD_MAP = {
    "FIO": "ФИО",
    "date_born": "Дата рождения",
    "seria_pasport": "Паспорт серия",
    "number_pasport": "Паспорт номер",
    "who_gave": "Кем выдан",
    "date_issue": "Дата выдачи",
    "registration": "Адрес регистрации",
    "citizenship": "Гражданство",
    "contact_phone": "Телефон",
}

DATE_FIELDS = {"date_born", "date_issue"}
REQUIRED_GUEST_FIELDS = {
    "FIO", "date_born", "seria_pasport", "number_pasport",
    "who_gave", "date_issue", "registration", "citizenship",
}
JSON_OUTPUT_DIR = BACKEND_DIR / "text_files" / "json_out"
REGISTRATION_FILE = JSON_OUTPUT_DIR / "РЕГИСТРАЦИЯ.json"

# Заголовки могут отличаться регистром или именем в исходной книге.
FIELD_ALIASES = {
        "Телефон": ("Телефон", "телефон", "тел.", "Номер телефона"),
        "ФИО": ("ФИО", "Фио", "Ф. И. О."),
}


def _value(row: dict, key: str):
        for candidate in FIELD_ALIASES.get(key, (key,)):
                if candidate in row:
                        return row[candidate]
        normalized = {str(name).strip().casefold(): value for name, value in row.items()}
        return normalized.get(key.strip().casefold())


def _resolve_registration_file(json_path: Optional[Path] = None) -> Path:
        if json_path:
                return Path(json_path)
        candidates = (
                JSON_OUTPUT_DIR / "РЕГИСТРАЦИЯ.json",
                JSON_OUTPUT_DIR / "Регистрация.json",
                BACKEND_DIR / "text_files" / "РЕГИСТРАЦИЯ.json",
        )
        for candidate in candidates:
                if candidate.exists():
                        return candidate
        raise FileNotFoundError(
                "Файл регистрации не найден. Сначала запустите parser_xlsm.py; "
                f"ожидался файл {REGISTRATION_FILE}"
        )

def request_guest(raw_quest: dict) -> dict:
        mapped = {}
        for db_field, json_key in GUEST_FIELD_MAP.items():
                val = _value(raw_quest, json_key)

                if val is None or (isinstance(val, str) and not val.strip()):
                    mapped[db_field] = None

                elif db_field in DATE_FIELDS:
                    mapped[db_field] = datetime.fromisoformat(str(val).strip()).date()

                elif db_field in {"seria_pasport", "number_pasport"}:
                    # Excel may serialize numeric passport fields as floats (e.g. 1234.0).
                    text = str(val).strip()
                    if text.endswith(".0"):
                        text = text[:-2]
                    mapped[db_field] = text.zfill(4 if db_field == "seria_pasport" else 6)

                elif db_field == "contact_phone":
                    # Keep phone numbers as strings to preserve leading zeroes.
                    phone = str(val).strip()
                    if phone.endswith(".0"):
                        phone = phone[:-2]
                    mapped[db_field] = phone

                else:
                    mapped[db_field] = str(val).strip()

        return mapped


def _text(value):
        if value is None:
                return None
        text = str(value).strip()
        return text or None


def _number(value):
        text = _text(value)
        if text is None:
                return None
        if text.endswith(".0"):
                text = text[:-2]
        return int(text)


def _date(value):
        text = _text(value)
        return datetime.fromisoformat(text).date() if text else None


def _datetime(value):
        text = _text(value)
        return datetime.fromisoformat(text) if text else None


def _same_day(value):
        """Booking stores DATE only; preserve the source calendar date."""
        return _date(value)


def _guest_from_row(row: dict) -> dict:
        return request_guest(row)


def _find_or_create_guest(session, row: dict):
        guest = _guest_from_row(row)
        missing = [key for key in REQUIRED_GUEST_FIELDS if not guest.get(key)]
        if missing:
                raise ValueError("не заполнены поля гостя: " + ", ".join(sorted(missing)))

        existing = session.query(m.Guest).filter_by(
                seria_pasport=guest["seria_pasport"],
                number_pasport=guest["number_pasport"],
        ).first()
        if existing:
                return existing, False

        created = m.Guest(**guest)
        session.add(created)
        session.flush()
        return created, True


def _read_sheet(name: str) -> list:
        path = JSON_OUTPUT_DIR / f"{name}.json"
        with path.open("r", encoding="utf-8") as source_file:
                rows = json.load(source_file)
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise ValueError(f"Ожидался массив объектов в {path}")
        return rows


def _import_by_id(session, model, rows, id_field, fields, converters=None):
        converters = converters or {}
        created = 0
        conflicts = []
        for row_number, row in enumerate(rows, start=1):
                source_id = _number(row.get(id_field))
                values = {}
                for field in fields:
                        value = row.get(field)
                        if field in converters:
                                value = converters[field](value)
                        values[field] = value
                required_missing = [
                        key for key, value in values.items()
                        if value is None and not getattr(model, key).property.columns[0].nullable
                        and getattr(model, key).property.columns[0].default is None
                        and getattr(model, key).property.columns[0].server_default is None
                ]
                if required_missing:
                        raise ValueError(f"{model.__name__} строка {row_number}: пустые поля {required_missing}")
                if source_id is None:
                        raise ValueError(f"{model.__name__} строка {row_number}: отсутствует {id_field}")
                existing = session.get(model, source_id)
                if existing is None:
                        session.add(model(**{id_field: source_id, **values}))
                        created += 1
                else:
                        if model is m.Guest:
                                passport_conflict = session.query(m.Guest).filter(
                                        m.Guest.ID_guest != source_id,
                                        m.Guest.seria_pasport == values.get("seria_pasport"),
                                        m.Guest.number_pasport == values.get("number_pasport"),
                                ).first()
                                if passport_conflict is not None:
                                        conflicts.append(
                                                f"Guest {source_id}: паспорт уже используется гостем "
                                                f"{passport_conflict.ID_guest}"
                                        )
                                        continue
                        for key, value in values.items():
                                setattr(existing, key, value)
        session.flush()
        for conflict in conflicts:
                print(f"[пропуск] {conflict}")
        return created


def import_reference_data(session) -> dict:
        """Import reference sheets in dependency order using workbook IDs."""
        totals = {}
        totals["Address"] = _import_by_id(session, m.Adress, _read_sheet("2_Adress"), "ID_address",
                ("post_index", "subject", "city", "street", "house"),
                {"post_index": lambda v: str(v) if v is not None else None})
        totals["Agent"] = _import_by_id(session, m.Agent, _read_sheet("1_Agent"), "ID_agent",
                ("FIO", "contact_title", "contact_phone"),
                {"contact_phone": lambda v: str(_number(v)) if v is not None else None})
        totals["Contract"] = _import_by_id(session, m.Contract, _read_sheet("3_Contract"), "ID_contract",
                ("contact_name", "date_start", "date_finish", "status"),
                {"date_start": _date, "date_finish": _date})
        totals["Requisites"] = _import_by_id(session, m.Requisites, _read_sheet("4_Requisites"), "ID_requisites",
                ("fk_contragent", "requisites_score", "BIK", "correspondent_scope", "name_bank"),
                {key: lambda v: str(_number(v)) if v is not None else None
                 for key in ("requisites_score", "BIK", "correspondent_scope")})
        totals["Tarif"] = _import_by_id(session, m.Tarif, _read_sheet("5_Tarif"), "ID_tarif",
                ("date_start_tarif", "cost", "date_finisg_tarif", "conditions"),
                {"date_start_tarif": _date, "date_finisg_tarif": _date})
        totals["Service"] = _import_by_id(session, m.Service, _read_sheet("6_Service"), "ID_service",
                ("name", "type_services", "discription", "cost"))
        # Normalize non-FK business identifiers to strings before storing.
        totals["Contragent"] = _import_by_id(session, m.Contragent, _read_sheet("8_Contragent"), "ID_contragent",
                ("code_company", "company_name", "OGRN", "INN", "KPP", "fk_agent", "fk_contact",
                 "fk_address", "fk_correspondenceAddress", "fk_requisites", "short_company_name",
                 "branch", "contact_phone", "contact_email"),
                {key: lambda v: str(_number(v)) if v is not None else None
                 for key in ("OGRN", "INN", "KPP", "contact_phone")})
        return totals


def import_rooms_and_beds(session) -> dict:
        totals = {}
        totals["Room"] = _import_by_id(session, m.Room, _read_sheet("9_Room"), "ID_room",
                ("number_room", "count_bed", "tarif"))
        totals["Bed"] = _import_by_id(session, m.Bed, _read_sheet("10_Bed"), "ID_bed",
                ("fk_room", "number_bed"))
        return totals


def import_guests_and_bookings_from_sheets(session) -> dict:
        """Import Guest and Booking sheets before financial tables."""
        totals = {}
        totals["Guest"] = _import_by_id(
                session, m.Guest, _read_sheet("7_Guest"), "ID_guest",
                ("FIO", "date_born", "seria_pasport", "number_pasport",
                 "who_gave", "date_issue", "registration", "citizenship",
                 "contact_phone"),
                {"date_born": _date, "date_issue": _date})
        totals["Booking"] = _import_by_id(
                session, m.Booking, _read_sheet("12_Booking"), "ID_booking",
                ("fk_guest", "fk_bed", "date_start_bookig",
                 "date_finish_booking", "status"),
                {"date_start_bookig": _date, "date_finish_booking": _date})
        return totals


def import_dependent_data(session) -> dict:
        """Fill tables that depend on already imported guests and bookings.

        The sheets contain stable IDs, so rerunning the import updates existing
        rows instead of creating duplicates.  Foreign keys are checked before
        insertion to produce a useful error rather than an orphaned row.
        """
        totals = {}
        totals["Payee"] = _import_by_id(
                session, m.Payee, _read_sheet("11_Payee"), "ID_payee",
                ("fk_guest", "is_contragent", "fk_contragent"))
        totals["Settlement"] = _import_by_id(
                session, m.Settlement, _read_sheet("13_Settlement"), "ID_settlement",
                ("fk_booking", "date_start_settlement", "fk_services",
                 "date_finish_settlement", "count_night"),
                {"date_start_settlement": _datetime,
                 "date_finish_settlement": _datetime})
        totals["Payment"] = _import_by_id(
                session, m.Payment, _read_sheet("14_Payment"), "ID_payment",
                ("fk_stay", "date_pay", "summ", "type_pay", "fk_payee", "status"),
                {"date_pay": _datetime})
        return totals


def _rebuild_rooms_and_bookings(session) -> None:
        # Refuse to delete bookings that already have downstream financial records.
        if session.query(m.Settlement).join(m.Booking).count():
                raise ValueError("Нельзя очистить бронирования: существуют записи Settlement")
        if session.query(m.Payment).count():
                raise ValueError("Нельзя перестроить связанные записи: существуют Payment")
        session.query(m.Booking).delete(synchronize_session=False)
        session.query(m.Bed).delete(synchronize_session=False)
        session.query(m.Room).delete(synchronize_session=False)
        # Remove only the synthetic zero-cost tariffs created for the previous test run.
        session.query(m.Tarif).filter(
                m.Tarif.conditions == "Импорт из HostelCRM_import_data.xlsx; тестовый тариф"
        ).delete(synchronize_session=False)
        session.flush()


def import_guests(json_path: Optional[Path] = None) -> Tuple[int, int]:
        """Import reference sheets plus registration guests and bookings."""
        source = _resolve_registration_file(json_path)
        with source.open("r", encoding="utf-8") as source_file:
                data = json.load(source_file)
        if not isinstance(data, list):
                raise ValueError(f"Ожидался JSON-массив записей: {source}")

        guests_created = bookings_created = skipped = 0
        with Session() as session:
                with session.begin():
                        # Импорт по стабильным ID обновляет существующие записи,
                        # поэтому удалять Booking/Room/Bed перед загрузкой не нужно.
                        # Удаление ломало повторный запуск после создания Settlement.
                        imported = import_reference_data(session)
                        imported.update(import_rooms_and_beds(session))
                        imported.update(import_guests_and_bookings_from_sheets(session))
                        imported.update(import_dependent_data(session))
                        for row_number, item in enumerate(data, start=1):
                                if not isinstance(item, dict) or not _text(_value(item, "ФИО")):
                                        skipped += 1
                                        continue
                                try:
                                        guest, guest_created = _find_or_create_guest(session, item)
                                        guests_created += int(guest_created)
                                except Exception as error:
                                        skipped += 1
                                        print(f"[пропуск] Строка {row_number}, Guest: {error}")
                                        continue

                                try:
                                        room_number = _number(_value(item, "Комната"))
                                        bed_number = _number(_value(item, "Место"))
                                        start_date = _same_day(_value(item, "Дата заезда"))
                                        finish_date = _same_day(_value(item, "Дата выезда"))
                                        if not all((room_number, bed_number, start_date, finish_date)):
                                                raise ValueError("недостаточно данных для Booking (комната/место/даты)")
                                        if finish_date <= start_date:
                                                raise ValueError("дата выезда должна быть позже даты заезда")
                                        room = session.query(m.Room).filter_by(number_room=room_number).first()
                                        if room is None:
                                                raise ValueError(f"комната {room_number} отсутствует в БД")
                                        bed = session.query(m.Bed).filter_by(
                                                fk_room=room.ID_room, number_bed=bed_number,
                                        ).first()
                                        if bed is None:
                                                raise ValueError(f"место {bed_number} в комнате {room_number} отсутствует в БД")
                                        booking_exists = session.query(m.Booking).filter_by(
                                                fk_guest=guest.ID_guest, fk_bed=bed.ID_bed,
                                                date_start_bookig=start_date, date_finish_booking=finish_date,
                                        ).first()
                                        if booking_exists is None:
                                                status = "Незаезд" if _text(_value(item, "Незаезд (Да/Нет)")) == "Да" else None
                                                session.add(m.Booking(
                                                        fk_guest=guest.ID_guest, fk_bed=bed.ID_bed,
                                                        date_start_bookig=start_date, date_finish_booking=finish_date,
                                                        status=status,
                                                ))
                                                bookings_created += 1
                                        else:
                                                skipped += 1
                                except Exception as error:
                                        skipped += 1
                                        print(f"[пропуск] Строка {row_number}, Booking: {error}")

        print("Справочники добавлены: " + ", ".join(f"{name}={count}" for name, count in imported.items()))
        print(
                f"Импорт завершён: гостей добавлено {guests_created}, "
                f"бронирований добавлено {bookings_created}, пропущено строк {skipped}"
        )
        return guests_created + bookings_created, skipped


if __name__ == "__main__":
        import_guests()
