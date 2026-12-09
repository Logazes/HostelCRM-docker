from datetime import date, datetime
from functools import wraps
from uuid import uuid4
import json
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from sqlalchemy import select, or_, text
from sqlalchemy.exc import IntegrityError

import model as db
from backend.db_engine import Session


TABLES = {
    "guests": ("Гости", db.Guest, ("ID_guest", "FIO", "date_born", "seria_pasport", "number_pasport", "contact_phone")),
    "rooms": ("Комнаты", db.Room, ("ID_room", "number_room", "count_bed", "tarif")),
    "beds": ("Койко-места", db.Bed, ("ID_bed", "fk_room", "number_bed")),
    "bookings": ("Бронирования", db.Booking, ("ID_booking", "fk_guest", "fk_bed", "date_start_bookig", "date_finish_booking", "status")),
    "services": ("Услуги", db.Service, ("ID_service", "name", "type_services", "cost")),
    "payments": ("Платежи", db.Payment, ("ID_payment", "fk_stay", "date_pay", "summ", "type_pay", "status")),
}


def _rows(entity, fields=None):
    fields = fields or tuple(column.name for column in entity.__table__.columns)
    with Session() as session:
        records = session.execute(select(entity)).scalars().all()
        return [{"values": [getattr(record, field) for field in fields], "id": getattr(record, fields[0])} for record in records]


def _admin_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.session.get("is_admin"):
            messages.error(request, "Раздел доступен только администратору.")
            return redirect("login")
        return view(request, *args, **kwargs)
    return wrapped


def _available_beds(start, finish, room_id=None):
    with Session() as session:
        query = select(db.Bed).order_by(db.Bed.fk_room, db.Bed.number_bed)
        if room_id is not None:
            query = query.where(db.Bed.fk_room == room_id)
        beds = session.execute(query).scalars().all()
        bookings = session.execute(
            select(db.Booking).where(
                db.Booking.date_start_bookig < finish,
                db.Booking.date_finish_booking > start,
                db.Booking.status.notin_(["Отменена", "Завершена"]),
            )
        ).scalars().all()
        occupied = {booking.fk_bed for booking in bookings}
        return [bed for bed in beds if bed.ID_bed not in occupied]



def _room_rows():
    with Session() as session:
        return session.execute(select(db.Room).order_by(db.Room.number_room).limit(10)).scalars().all()


def _parse_json(request):
    try:
        return json.loads(request.body or b"{}")
    except (TypeError, json.JSONDecodeError):
        return None


def _guest_payload(guest, session=None, private=False):
    payload = {
        "id": guest.ID_guest,
        "full_name": guest.FIO.strip(),
        "phone": (guest.contact_phone or "").strip(),
    }
    if private:
        extra = session.scalars(select(db.GuestExtra).where(db.GuestExtra.fk_guest == guest.ID_guest)).first() if session else None
        payload.update({
            "date_born": guest.date_born.isoformat() if guest.date_born else "",
            "seria_pasport": guest.seria_pasport.strip(),
            "number_pasport": guest.number_pasport.strip(),
            "who_gave": guest.who_gave.strip(),
            "date_issue": guest.date_issue.isoformat() if guest.date_issue else "",
            "registration": guest.registration.strip(),
            "citizenship": guest.citizenship.strip(),
            "comment": extra.comment if extra else "",
        })
    return payload


def _room_payload(room, session):
    tariff = session.get(db.Tarif, room.tarif)
    catalog = session.scalars(select(db.RoomCatalog).where(db.RoomCatalog.fk_room == room.ID_room)).first()
    return {
        "id": room.ID_room,
        "number": str(room.number_room),
        "title": catalog.title if catalog else f"Комната №{room.number_room}",
        "category": catalog.category if catalog else "Размещение",
        "capacity": room.count_bed,
        "price_per_night": float(tariff.cost or 0) if tariff else 0,
        "status": "Свободна",
        "desc": catalog.description if catalog and catalog.description else "Уютное место для отдыха.",
        "image_url": catalog.image_url if catalog else "",
        "is_published": catalog.is_published if catalog else True,
    }


def _booking_payload(booking, session, guests_count=None):
    bed = session.get(db.Bed, booking.fk_bed)
    room = session.get(db.Room, bed.fk_room) if bed else None
    guest = session.get(db.Guest, booking.fk_guest)
    tariff = session.get(db.Tarif, room.tarif) if room else None
    nights = (booking.date_finish_booking - booking.date_start_bookig).days
    price = Decimal(tariff.cost or 0) if tariff else Decimal("0")
    if guests_count is None:
        guests_count = session.query(db.Booking).filter(
            db.Booking.fk_guest == booking.fk_guest,
            db.Booking.date_start_bookig == booking.date_start_bookig,
            db.Booking.date_finish_booking == booking.date_finish_booking,
            db.Booking.status == booking.status,
        ).count()
    return {
        "id": booking.ID_booking,
        "guest_id": booking.fk_guest,
        "room_id": room.ID_room if room else None,
        "bed_id": booking.fk_bed,
        "guests_count": max(1, guests_count),
        "comment": getattr(booking, "comment", "") or "",
        "check_in": booking.date_start_bookig.isoformat(),
        "check_out": booking.date_finish_booking.isoformat(),
        "total_price": float(price * nights),
        "status": (booking.status or "Новая онлайн-заявка").strip(),
        "guest": _guest_payload(guest) if guest else None,
        "room": _room_payload(room, session) if room else None,
    }


def _contragent_payload(record, session):
    agent = session.get(db.Agent, record.fk_agent)
    contract = session.get(db.Contract, record.fk_contact)
    address = session.get(db.Adress, record.fk_address)
    return {
        "id": record.ID_contragent,
        "company_name": record.company_name.strip(),
        "short_company_name": (record.short_company_name or "").strip(),
        "inn": record.INN.strip(),
        "ogrn": record.OGRN.strip(),
        "kpp": record.KPP.strip(),
        "contact_name": agent.FIO.strip() if agent else "",
        "contact_phone": (agent.contact_phone or "").strip() if agent else "",
        "contract": contract.contact_name.strip() if contract else "",
        "address": f"{address.city.strip()}, {(address.street or '').strip()} {(address.house or '').strip()}" if address else "",
    }


def _payment_payload(payment, session):
    settlement = session.get(db.Settlement, payment.fk_stay)
    booking = session.get(db.Booking, settlement.fk_booking) if settlement else None
    return {
        "id": payment.ID_payment,
        "booking_id": booking.ID_booking if booking else None,
        "description": "Оплата проживания",
        "method": (payment.type_pay or "").strip(),
        "amount": float(payment.summ or 0),
        "date_pay": payment.date_pay.isoformat() if payment.date_pay else None,
        "status": (payment.status or "Ожидает оплаты").strip(),
    }


@ensure_csrf_cookie
def api_database(request):
    if request.method != "GET":
        return JsonResponse({"detail": "Метод не поддерживается"}, status=405)
    with Session() as session:
        rooms = [_room_payload(room, session) for room in session.scalars(select(db.Room).order_by(db.Room.number_room).limit(10))]
        bookings = [_booking_payload(booking, session) for booking in session.scalars(select(db.Booking).order_by(db.Booking.ID_booking.desc()))]
        if request.session.get("is_admin"):
            guests = [_guest_payload(guest, session, True) for guest in session.scalars(select(db.Guest).order_by(db.Guest.ID_guest))]
            contragents = [_contragent_payload(item, session) for item in session.scalars(select(db.Contragent).order_by(db.Contragent.ID_contragent))]
            agents = [{"id": item.ID_agent, "name": item.FIO.strip(), "title": item.contact_title.strip(), "phone": (item.contact_phone or "").strip()} for item in session.scalars(select(db.Agent).order_by(db.Agent.ID_agent))]
            requisites = [{"id": item.ID_requisites, "company": item.fk_contragent, "account": item.requisites_score.strip(), "bik": item.BIK.strip(), "correspondent_account": item.correspondent_scope.strip(), "bank": (item.name_bank or "").strip()} for item in session.scalars(select(db.Requisites).order_by(db.Requisites.ID_requisites))]
            payments = [_payment_payload(payment, session) for payment in session.scalars(select(db.Payment).order_by(db.Payment.ID_payment.desc()))]
        else:
            guests, payments, contragents, agents, requisites = [], [], [], [], []
            bookings = [{key: booking[key] for key in ("room_id", "check_in", "check_out", "status")} for booking in bookings]
    return JsonResponse({"rooms": rooms, "guests": guests, "bookings": bookings, "payments": payments, "contragents": contragents, "agents": agents, "requisites": requisites, "is_admin": bool(request.session.get("is_admin"))})


@ensure_csrf_cookie
def api_public_booking(request):
    if request.method != "POST":
        return JsonResponse({"detail": "Метод не поддерживается"}, status=405)
    payload = _parse_json(request)
    if not isinstance(payload, dict):
        return JsonResponse({"detail": "Ожидается JSON"}, status=400)
    try:
        room_id = int(payload["room_id"])
        guests_count = int(payload.get("guests_count", 1))
        start = date.fromisoformat(payload["check_in"])
        finish = date.fromisoformat(payload["check_out"])
        full_name = str(payload["full_name"]).strip()
        phone = str(payload["phone"]).strip()
        if guests_count < 1 or not full_name or not phone or finish <= start:
            raise ValueError("Проверьте данные, даты и количество гостей")
        with Session() as session, session.begin():
            room = session.get(db.Room, room_id)
            if not room:
                return JsonResponse({"detail": "Комната не найдена"}, status=404)
            beds = list(session.scalars(select(db.Bed).where(db.Bed.fk_room == room_id).order_by(db.Bed.number_bed)))
            if not beds:
                raise ValueError("Для комнаты не созданы койко-места")
            occupied = session.scalars(select(db.Booking).where(
                db.Booking.fk_bed.in_([bed.ID_bed for bed in beds]),
                db.Booking.date_start_bookig < finish,
                db.Booking.date_finish_booking > start,
                db.Booking.status.notin_(["Отменена", "Завершена"]),
            )).all()
            occupied_ids = {booking.fk_bed for booking in occupied}
            free_beds = [item for item in beds if item.ID_bed not in occupied_ids]
            if len(free_beds) < guests_count:
                raise ValueError("На выбранные даты недостаточно свободных мест для всех гостей")
            guest = session.scalars(select(db.Guest).where(db.Guest.contact_phone == phone)).first()
            if not guest:
                guest = db.Guest(FIO=full_name[:40], date_born=date.fromisoformat(payload["date_born"]) if payload.get("date_born") else date(1900, 1, 1),
                    seria_pasport=str(payload.get("seria_pasport", "0000"))[:4],
                    number_pasport=str(payload.get("number_pasport", uuid4().hex[:6]))[:6],
                    who_gave=str(payload.get("who_gave", "Онлайн-заявка"))[:30],
                    date_issue=date.fromisoformat(payload["date_issue"]) if payload.get("date_issue") else date.today(),
                    registration=str(payload.get("registration", "Не указана"))[:100],
                    citizenship=str(payload.get("citizenship", "Не указано"))[:15], contact_phone=phone[:15])
                session.add(guest)
                session.flush()
            bookings = []
            for bed in free_beds[:guests_count]:
                booking = db.Booking(fk_guest=guest.ID_guest, fk_bed=bed.ID_bed,
                    date_start_bookig=start, date_finish_booking=finish,
                    status="Новая онлайн-заявка", comment=str(payload.get("comment", ""))[:500])
                session.add(booking)
                bookings.append(booking)
            session.flush()
            return JsonResponse({"status": "ok", "booking_id": bookings[0].ID_booking, "booking_ids": [item.ID_booking for item in bookings], "guests_count": guests_count})
    except (KeyError, TypeError, ValueError, IntegrityError) as error:
        return JsonResponse({"detail": str(error)}, status=400)


def _api_admin(request):
    return request.session.get("is_admin")


def _api_error(message, status=400):
    return JsonResponse({"detail": message}, status=status)


@ensure_csrf_cookie
def api_admin_table(request, table):
    if not _api_admin(request):
        return _api_error("Требуется авторизация администратора", 403)
    if table not in {"rooms", "guests", "bookings", "payments", "agents", "requisites", "contragents"}:
        return _api_error("Неизвестный раздел", 404)
    payload = _parse_json(request)
    try:
        with Session() as session, session.begin():
            if table == "guests":
                if request.method == "POST":
                    data = payload or {}
                    guest = db.Guest(FIO=str(data.get("full_name", "")).strip()[:40],
                        date_born=date.fromisoformat(data.get("date_born")) if data.get("date_born") else date(1900, 1, 1),
                        seria_pasport=str(data.get("seria_pasport", "0000"))[:4],
                        number_pasport=str(data.get("number_pasport", uuid4().hex[:6]))[:6],
                        who_gave=str(data.get("who_gave", "Администратор"))[:30],
                        date_issue=date.fromisoformat(data.get("date_issue")) if data.get("date_issue") else date.today(),
                        registration=str(data.get("registration", "Не указана"))[:100],
                        citizenship=str(data.get("citizenship", "Не указано"))[:15], contact_phone=str(data.get("phone", ""))[:15])
                    if not guest.FIO:
                        raise ValueError("ФИО обязательно")
                    session.add(guest); session.flush()
                    if data.get("comment"):
                        session.add(db.GuestExtra(fk_guest=guest.ID_guest, comment=str(data["comment"])[:1000]))
                    return JsonResponse(_guest_payload(guest, session, True), status=201)
            elif table == "rooms":
                if request.method == "POST":
                    data = payload or {}
                    tariff = db.Tarif(cost=int(data.get("price_per_night", 0) or 0), conditions="Создано администратором")
                    session.add(tariff); session.flush()
                    room = db.Room(number_room=int(data["number"]), count_bed=int(data["capacity"]), tarif=tariff.ID_tarif)
                    session.add(room); session.flush()
                    for number in range(1, room.count_bed + 1):
                        session.add(db.Bed(fk_room=room.ID_room, number_bed=number))
                    return JsonResponse(_room_payload(room, session), status=201)
            elif table == "bookings" and request.method == "POST":
                data = payload or {}
                start = date.fromisoformat(data["check_in"]); finish = date.fromisoformat(data["check_out"])
                if finish <= start: raise ValueError("Некорректные даты")
                guests_count = int(data.get("guests_count", 1))
                if guests_count < 1: raise ValueError("Количество гостей должно быть положительным")
                beds = list(session.scalars(select(db.Bed).where(db.Bed.fk_room == int(data["room_id"]))))
                occupied = session.scalars(select(db.Booking).where(db.Booking.fk_bed.in_([b.ID_bed for b in beds]), db.Booking.date_start_bookig < finish, db.Booking.date_finish_booking > start, db.Booking.status.notin_(["Отменена", "Завершена"]))).all()
                free_beds = [b for b in beds if b.ID_bed not in {x.fk_bed for x in occupied}]
                if len(free_beds) < guests_count: raise ValueError("Недостаточно свободных мест")
                bookings = []
                for bed in free_beds[:guests_count]:
                    booking = db.Booking(fk_guest=int(data["guest_id"]), fk_bed=bed.ID_bed, date_start_bookig=start, date_finish_booking=finish, status=data.get("status", "Подтверждена"))
                    session.add(booking); bookings.append(booking)
                session.flush()
                return JsonResponse(_booking_payload(bookings[0], session) | {"booking_ids": [item.ID_booking for item in bookings], "guests_count": guests_count}, status=201)
            elif table in {"agents", "requisites", "contragents"} and request.method == "POST":
                data = payload or {}
                if table == "agents":
                    fio = str(data.get("name", "")).strip()
                    title = str(data.get("title", "")).strip()
                    if not fio or not title: raise ValueError("ФИО и должность обязательны")
                    record = db.Agent(FIO=fio[:40], contact_title=title, contact_phone=str(data.get("phone", ""))[:15])
                    session.add(record); session.flush()
                    return JsonResponse({"id": record.ID_agent, "name": record.FIO.strip(), "title": record.contact_title.strip(), "phone": (record.contact_phone or "").strip()}, status=201)
                if table == "requisites":
                    account = str(data.get("account", "")).strip()
                    if not account: raise ValueError("Расчётный счёт обязателен")
                    record = db.Requisites(fk_contragent=str(data.get("company", ""))[:200], requisites_score=account[:20], BIK=str(data.get("bik", ""))[:9], correspondent_scope=str(data.get("correspondent_account", ""))[:20], name_bank=str(data.get("bank", ""))[:200])
                    session.add(record); session.flush()
                    return JsonResponse({"id": record.ID_requisites, "company": record.fk_contragent, "account": record.requisites_score.strip(), "bik": record.BIK.strip(), "correspondent_account": record.correspondent_scope.strip(), "bank": (record.name_bank or "").strip()}, status=201)
                company = str(data.get("company_name", "")).strip()
                if not company: raise ValueError("Название организации обязательно")
                agent = session.get(db.Agent, int(data["agent_id"])) if data.get("agent_id") else db.Agent(FIO=str(data.get("contact_name", "Контактное лицо"))[:40], contact_title=str(data.get("contact_title", "Контакт")), contact_phone=str(data.get("contact_phone", ""))[:15])
                if not agent in session: session.add(agent); session.flush()
                requisites = session.get(db.Requisites, int(data["requisites_id"])) if data.get("requisites_id") else db.Requisites(fk_contragent=company, requisites_score=str(data.get("account", ""))[:20], BIK=str(data.get("bik", ""))[:9], correspondent_scope=str(data.get("correspondent_account", ""))[:20], name_bank=str(data.get("bank", ""))[:200])
                if not requisites in session: session.add(requisites); session.flush()
                address_data = {"post_index": str(data.get("post_index", "")), "subject": str(data.get("subject", "")), "city": str(data.get("city", "")), "street": str(data.get("street", "")), "house": str(data.get("house", ""))}
                if not address_data["city"]: raise ValueError("Город обязателен")
                address = db.Adress(**address_data); correspondence = db.Adress(**address_data)
                contract = db.Contract(contact_name=str(data.get("contract", "Договор"))[:200], status="Действует")
                session.add_all([address, correspondence, contract]); session.flush()
                record = db.Contragent(code_company=str(data.get("code_company", company))[:200], company_name=company, OGRN=str(data.get("ogrn", "")), INN=str(data.get("inn", "")), KPP=str(data.get("kpp", "")), fk_agent=agent.ID_agent, fk_contact=contract.ID_contract, fk_address=address.ID_address, fk_correspondenceAddress=correspondence.ID_address, fk_requisites=requisites.ID_requisites, short_company_name=str(data.get("short_company_name", "")), branch=str(data.get("branch", "")), contact_phone=str(data.get("contact_phone", ""))[:15], contact_email=str(data.get("contact_email", "")))
                session.add(record); session.flush()
                return JsonResponse(_contragent_payload(record, session), status=201)
            elif table == "payments" and request.method == "POST":
                raise ValueError("Новый платеж требует связанного проживания и плательщика")
            else:
                raise ValueError("Операция не поддерживается")
    except (KeyError, TypeError, ValueError, IntegrityError) as error:
        return _api_error(str(error))


@ensure_csrf_cookie
def api_admin_record(request, table, object_id):
    if not _api_admin(request):
        return _api_error("Требуется авторизация администратора", 403)
    entity_map = {"rooms": db.Room, "guests": db.Guest, "bookings": db.Booking, "payments": db.Payment, "agents": db.Agent, "requisites": db.Requisites, "contragents": db.Contragent}
    entity = entity_map.get(table)
    if not entity or request.method not in {"PATCH", "DELETE"}:
        return _api_error("Операция не поддерживается", 400)
    payload = _parse_json(request) or {}
    try:
        with Session() as session, session.begin():
            record = session.get(entity, object_id)
            if not record: return _api_error("Запись не найдена", 404)
            if request.method == "DELETE":
                session.delete(record)
                return JsonResponse({"status": "ok"})
            if table == "bookings":
                if "status" in payload: record.status = str(payload["status"])
                if "check_in" in payload: record.date_start_bookig = date.fromisoformat(payload["check_in"])
                if "check_out" in payload: record.date_finish_booking = date.fromisoformat(payload["check_out"])
                if "comment" in payload: record.comment = str(payload["comment"])[:500]
                return JsonResponse(_booking_payload(record, session))
            if table == "guests":
                date_fields = {"date_born": "date_born", "date_issue": "date_issue"}
                if "full_name" in payload: record.FIO = str(payload["full_name"])[:40]
                if "phone" in payload: record.contact_phone = str(payload["phone"])[:15]
                for key, field in date_fields.items():
                    if key in payload: setattr(record, field, date.fromisoformat(payload[key]))
                for key, field in (("seria_pasport", "seria_pasport"), ("number_pasport", "number_pasport"), ("who_gave", "who_gave"), ("registration", "registration"), ("citizenship", "citizenship")):
                    if key in payload: setattr(record, field, str(payload[key]))
                if "comment" in payload:
                    extra = session.scalars(select(db.GuestExtra).where(db.GuestExtra.fk_guest == record.ID_guest)).first()
                    if not extra: extra = db.GuestExtra(fk_guest=record.ID_guest); session.add(extra)
                    extra.comment = str(payload["comment"])[:1000]
                return JsonResponse(_guest_payload(record, session, True))
            if table == "rooms":
                if "number" in payload: record.number_room = int(payload["number"])
                if "capacity" in payload: record.count_bed = int(payload["capacity"])
                if "price_per_night" in payload:
                    tariff = session.get(db.Tarif, record.tarif)
                    if tariff: tariff.cost = int(payload["price_per_night"])
                catalog = session.scalars(select(db.RoomCatalog).where(db.RoomCatalog.fk_room == record.ID_room)).first()
                if not catalog:
                    catalog = db.RoomCatalog(fk_room=record.ID_room); session.add(catalog)
                for key in ("title", "category", "description", "image_url"):
                    if key in payload: setattr(catalog, key, str(payload[key])[:2000])
                existing_beds = session.scalars(select(db.Bed).where(db.Bed.fk_room == record.ID_room).order_by(db.Bed.number_bed)).all()
                for bed in existing_beds[record.count_bed:]:
                    if not session.scalars(select(db.Booking).where(db.Booking.fk_bed == bed.ID_bed)).first():
                        session.delete(bed)
                existing_numbers = {bed.number_bed for bed in existing_beds}
                for number in range(1, record.count_bed + 1):
                    if number not in existing_numbers:
                        session.add(db.Bed(fk_room=record.ID_room, number_bed=number))
                return JsonResponse(_room_payload(record, session))
            if table == "agents":
                if "name" in payload: record.FIO = str(payload["name"])[:40]
                if "title" in payload: record.contact_title = str(payload["title"])
                if "phone" in payload: record.contact_phone = str(payload["phone"])[:15]
                return JsonResponse({"id": record.ID_agent, "name": record.FIO.strip(), "title": record.contact_title.strip(), "phone": (record.contact_phone or "").strip()})
            if table == "requisites":
                for key, field, limit in (("company", "fk_contragent", 200), ("account", "requisites_score", 20), ("bik", "BIK", 9), ("correspondent_account", "correspondent_scope", 20), ("bank", "name_bank", 200)):
                    if key in payload: setattr(record, field, str(payload[key])[:limit])
                return JsonResponse({"id": record.ID_requisites, "company": record.fk_contragent, "account": record.requisites_score.strip(), "bik": record.BIK.strip(), "correspondent_account": record.correspondent_scope.strip(), "bank": (record.name_bank or "").strip()})
            if table == "contragents":
                for key, field in (("company_name", "company_name"), ("short_company_name", "short_company_name"), ("inn", "INN"), ("ogrn", "OGRN"), ("kpp", "KPP"), ("contact_phone", "contact_phone"), ("contact_email", "contact_email"), ("branch", "branch")):
                    if key in payload: setattr(record, field, str(payload[key]))
                return JsonResponse(_contragent_payload(record, session))
            if table == "payments":
                if "amount" in payload: record.summ = Decimal(str(payload["amount"]))
                if "method" in payload: record.type_pay = str(payload["method"])[:15]
                if "status" in payload: record.status = str(payload["status"])
                return JsonResponse(_payment_payload(record, session))
    except (KeyError, TypeError, ValueError, IntegrityError) as error:
        return _api_error(str(error))


def simple_page(request):
    return render(request, "simple.html")


def home(request):
    return render(request, "pages/home.html", {"rooms": _room_rows(), "booking_done": request.GET.get("booking") == "ok"})


def login_view(request):
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        if username == "admin" and password == "admin123":
            request.session["is_admin"] = True
            request.session["admin_name"] = "Администратор"
            return redirect("admin_dashboard")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect("home")
        messages.error(request, "Неверный логин или пароль.")
    return render(request, "pages/login.html")


def logout_view(request):
    request.session.flush()
    logout(request)
    return redirect("home")


def book_room(request):
    if request.method != "POST":
        return redirect("home")
    try:
        start = date.fromisoformat(request.POST["date_start"])
        finish = date.fromisoformat(request.POST["date_finish"])
        if finish <= start:
            raise ValueError("Дата выезда должна быть позже даты заезда.")
        available = _available_beds(start, finish)
        if not available:
            raise ValueError("На выбранные даты нет свободных мест.")
        guest = db.Guest(
            FIO=request.POST["FIO"].strip(),
            date_born=date(1900, 1, 1),
            seria_pasport=f"W{uuid4().hex[:3].upper()}",
            number_pasport=uuid4().hex[:6],
            who_gave="Онлайн-заявка",
            date_issue=date.today(),
            registration=request.POST.get("phone", "")[:100] or "Не указана",
            citizenship="Не указано",
            contact_phone=request.POST.get("phone", "")[:15],
        )
        with Session() as session, session.begin():
            session.add(guest)
            session.flush()
            session.add(db.Booking(
                fk_guest=guest.ID_guest,
                fk_bed=available[0].ID_bed,
                date_start_bookig=start,
                date_finish_booking=finish,
                status="Новая онлайн-заявка",
            ))
        response = redirect("home")
        response["Location"] += "?booking=ok"
        return response
    except (KeyError, ValueError, IntegrityError) as error:
        messages.error(request, f"Не удалось оформить бронь: {error}")
        return redirect("home")


@_admin_required
def admin_dashboard(request):
    table_key = request.GET.get("table", "bookings")
    if table_key not in TABLES:
        table_key = "bookings"
    title, entity, fields = TABLES[table_key]
    records = _rows(entity, fields)
    return render(request, "pages/admin.html", {"tables": TABLES, "table_key": table_key, "title": title, "fields": fields, "records": records})


@_admin_required
def admin_delete(request, table_key, object_id):
    if request.method == "POST" and table_key in TABLES:
        _, entity, fields = TABLES[table_key]
        primary_key = fields[0]
        with Session() as session, session.begin():
            record = session.get(entity, object_id)
            if record:
                session.delete(record)
    return redirect(f"/admin/?table={table_key}")
