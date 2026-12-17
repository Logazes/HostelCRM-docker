from datetime import date, datetime, timedelta
from functools import wraps
from uuid import uuid4
import json
from decimal import Decimal
from pathlib import Path
from io import BytesIO
from zipfile import BadZipFile, ZipFile
from xml.etree.ElementTree import Element, ParseError, SubElement, tostring

from defusedxml.common import DefusedXmlException
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.core.files.storage import default_storage
from django.http import FileResponse, HttpRequest, HttpResponse, JsonResponse
from django.http.multipartparser import MultiPartParser, MultiPartParserError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.read_only import EMPTY_CELL
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import Boolean, Date, DateTime, Integer, Numeric, String, func, select, or_, text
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
        if not _api_admin(request):
            messages.error(request, "Раздел доступен только администратору.")
            return redirect("login")
        return view(request, *args, **kwargs)
    return wrapped


class _BookingConflict(ValueError):
    pass


def _reserve_booking_write(session):
    """Serialize availability reads with booking writes."""
    dialect_name = session.get_bind().dialect.name
    if dialect_name == "sqlite":
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
    elif dialect_name == "postgresql":
        session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": 7429103})


def _booking_is_active():
    return or_(db.Booking.status.is_(None), func.trim(db.Booking.status).notin_(["Отменена", "Завершена"]))


def _booking_is_active_for_status(status):
    return status is None or str(status).strip() not in {"Отменена", "Завершена"}


def _available_beds_in_session(session, start, finish, room_id=None, exclude_booking_id=None):
    query = (select(db.Bed)
             .join(db.Room, db.Room.ID_room == db.Bed.fk_room)
             .where(db.Bed.number_bed <= db.Room.count_bed)
             .order_by(db.Bed.fk_room, db.Bed.number_bed))
    if room_id is not None:
        query = query.where(db.Bed.fk_room == room_id)
    occupied_query = select(db.Booking.ID_booking).where(
        db.Booking.fk_bed == db.Bed.ID_bed,
        db.Booking.date_start_bookig < finish,
        db.Booking.date_finish_booking > start,
        _booking_is_active(),
    )
    ongoing_stay = select(db.Settlement.ID_settlement).join(
        db.Booking, db.Booking.ID_booking == db.Settlement.fk_booking
    ).where(
        db.Booking.fk_bed == db.Bed.ID_bed,
        func.date(db.Settlement.date_start_settlement) < finish,
        or_(db.Settlement.date_finish_settlement.is_(None), func.date(db.Settlement.date_finish_settlement) > start),
    )
    if exclude_booking_id is not None:
        occupied_query = occupied_query.where(db.Booking.ID_booking != exclude_booking_id)
        ongoing_stay = ongoing_stay.where(db.Booking.ID_booking != exclude_booking_id)
    return list(session.scalars(query.where(~occupied_query.exists(), ~ongoing_stay.exists())))


def _available_beds(start, finish, room_id=None):
    with Session() as session:
        return _available_beds_in_session(session, start, finish, room_id)


def _room_rows():
    with Session() as session:
        return session.execute(select(db.Room).order_by(db.Room.number_room).limit(10)).scalars().all()


def _parse_json(request):
    try:
        return json.loads(request.body or b"{}")
    except (TypeError, json.JSONDecodeError):
        return None


def _record_payload(request, table):
    if table != "rooms" or request.content_type != "multipart/form-data" or request.method not in {"POST", "PATCH"}:
        return _parse_json(request) or {}, []
    if request.method == "POST":
        return request.POST.dict(), request.FILES.getlist("images")
    # Django does not populate POST or FILES on PATCH. Register cleanup for temporary uploads.
    fields, files = MultiPartParser(request.META, request, request.upload_handlers, request.encoding).parse()
    request._files = files
    return fields.dict(), files.getlist("images")


def _photo_extension(image):
    header = image.read(16)
    image.seek(0)
    if header.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if header.startswith(b"RIFF") and header[8:12] == b"WEBP" and header[12:16] in (b"VP8 ", b"VP8L", b"VP8X"):
        return "webp"
    raise ValueError("Выберите изображение JPEG, PNG, GIF или WebP")


def _room_image_urls(files):
    if not files:
        return None
    if any(not 0 < image.size <= 10 * 1024 * 1024 for image in files):
        raise ValueError("Размер изображения должен быть от 1 байта до 10 МБ")
    extensions = [_photo_extension(image) for image in files]
    urls = []
    for image, extension in zip(files, extensions):
        relative_path = f"room-images/{uuid4().hex}.{extension}"
        saved_path = default_storage.save(relative_path, image)
        urls.append(default_storage.url(saved_path))
    return urls


def _guest_phone_digits(value):
    return "".join(char for char in (value or "") if char in "0123456789")


def _guest_phone(value):
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError("Телефон должен быть строкой")
    digits = _guest_phone_digits(value)
    if not 1 <= len(digits) <= 15 or any(char not in "0123456789+ ()-." for char in value):
        raise ValueError("Введите телефон: до 15 цифр без знака «+»")
    return digits


def _guest_fields(payload, *, creating=False):
    fields = {}
    for key, column, label, limit in (
        ("full_name", "FIO", "ФИО", 40),
        ("seria_pasport", "seria_pasport", "Серия паспорта", 4),
        ("number_pasport", "number_pasport", "Номер паспорта", 6),
        ("who_gave", "who_gave", "Кем выдан паспорт", 30),
        ("registration", "registration", "Адрес регистрации", 100),
        ("citizenship", "citizenship", "Гражданство", 15),
    ):
        if creating or key in payload:
            value = payload.get(key)
            if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
                raise ValueError(f"{label}: заполните поле (до {limit} символов)")
            fields[column] = value.strip()
    for key in ("date_born", "date_issue"):
        if creating or key in payload:
            fields[key] = date.fromisoformat(payload.get(key, ""))
    if "phone" in payload:
        fields["contact_phone"] = _guest_phone(payload["phone"])
    return fields


def _delete_guest(guest, session):
    if guest.Booking or guest.Payee:
        raise ValueError("Нельзя удалить гостя: с ним связаны бронирования или записи плательщика.")
    session.query(db.GuestExtra).filter_by(fk_guest=guest.ID_guest).delete()
    session.delete(guest)


def _guest_payload(guest, session=None, private=False):
    payload = {
        "id": guest.ID_guest,
        "full_name": guest.FIO.strip(),
        "phone": _guest_phone_digits(guest.contact_phone),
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


def _free_places_today(session):
    today = timezone.localdate()
    occupied = select(db.Booking.ID_booking).where(
        db.Booking.fk_bed == db.Bed.ID_bed,
        db.Booking.date_start_bookig <= today,
        db.Booking.date_finish_booking > today,
        or_(db.Booking.status.is_(None), func.trim(db.Booking.status).notin_(["Отменена", "Завершена"])),
    ).exists()
    return dict(session.execute(
        select(db.Bed.fk_room, func.count(db.Bed.ID_bed))
        .join(db.Room, db.Room.ID_room == db.Bed.fk_room)
        .where(db.Bed.number_bed <= db.Room.count_bed, ~occupied)
        .group_by(db.Bed.fk_room)
    ).all())


def _room_payload(room, session):
    tariff = session.get(db.Tarif, room.tarif)
    catalog = session.scalars(select(db.RoomCatalog).where(db.RoomCatalog.fk_room == room.ID_room)).first()
    images = list(session.scalars(select(db.RoomImage).where(db.RoomImage.fk_room == room.ID_room).order_by(db.RoomImage.position, db.RoomImage.ID_image)))
    image_urls = [image.image_url for image in images]
    if not image_urls and catalog and catalog.image_url:
        image_urls = [catalog.image_url]
    return {
        "id": room.ID_room,
        "number": str(room.number_room),
        "title": catalog.title if catalog else f"Комната №{room.number_room}",
        "category": catalog.category if catalog else "Размещение",
        "capacity": room.count_bed,
        "price_per_night": float(tariff.cost or 0) if tariff else 0,
        "status": "Свободна",
        "desc": catalog.description if catalog and catalog.description else "Уютное место для отдыха.",
        "image_url": image_urls[0] if image_urls else (catalog.image_url if catalog else ""),
        "images": image_urls,
        "is_published": catalog.is_published if catalog else True,
    }


def _booking_payload(booking, session):
    bed = session.get(db.Bed, booking.fk_bed)
    room = session.get(db.Room, bed.fk_room) if bed else None
    guest = session.get(db.Guest, booking.fk_guest)
    tariff = session.get(db.Tarif, room.tarif) if room else None
    nights = (booking.date_finish_booking - booking.date_start_bookig).days
    price = Decimal(tariff.cost or 0) if tariff else Decimal("0")
    return {
        "id": booking.ID_booking,
        "guest_id": booking.fk_guest,
        "room_id": room.ID_room if room else None,
        "bed_id": booking.fk_bed,
        "bed_number": bed.number_bed if bed else None,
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
    services = session.execute(select(db.Service.ID_service, db.Service.name)
        .join(db.PaymentService, db.PaymentService.fk_service == db.Service.ID_service)
        .where(db.PaymentService.fk_payment == payment.ID_payment).order_by(db.Service.ID_service)).all()
    return {
        "id": payment.ID_payment,
        "booking_id": booking.ID_booking if booking else None,
        "payee_id": payment.fk_payee,
        "service_ids": [service_id for service_id, _ in services],
        "description": ", ".join(name.strip() for _, name in services) if services else "Оплата проживания",
        "method": (payment.type_pay or "").strip(),
        "amount": float(payment.summ or 0),
        "date_pay": payment.date_pay.isoformat() if payment.date_pay else None,
        "status": (payment.status or "Ожидает оплаты").strip(),
    }


def _update_payment(payment, payload, session):
    if "amount" in payload:
        try:
            amount = Decimal(str(payload["amount"]))
            if not amount.is_finite() or abs(amount) >= 10**12 or amount != amount.quantize(Decimal('0.01')):
                raise ValueError
        except (ValueError, ArithmeticError) as error:
            raise ValueError("Укажите корректную сумму с точностью до копеек") from error
        payment.summ = amount
    if "method" in payload:
        method = payload["method"]
        if not isinstance(method, str) or not 1 <= len(method.strip()) <= 15:
            raise ValueError("Укажите способ оплаты (до 15 символов)")
        payment.type_pay = method.strip()
    if "status" in payload:
        if payload["status"] not in ("Оплачено", "Ожидает оплаты", "Возврат"):
            raise ValueError("Неизвестный статус платежа")
        payment.status = payload["status"]
    if "service_ids" in payload:
        ids = payload["service_ids"]
        if not isinstance(ids, list) or any(type(i) is not int or not 0 < i < 2**63 for i in ids):
            raise ValueError("Выберите услуги из списка")
        service_ids = set(ids)
        existing = set(session.scalars(select(db.Service.ID_service).where(db.Service.ID_service.in_(service_ids))))
        if existing != service_ids:
            raise ValueError("Одна или несколько услуг не найдены")
        session.query(db.PaymentService).filter_by(fk_payment=payment.ID_payment).delete()
        session.add_all(db.PaymentService(fk_payment=payment.ID_payment, fk_service=i) for i in sorted(service_ids))


def _delete_payment_or_service(table, record, session):
    if table == "services" and (record.Settlement or session.scalar(select(db.PaymentService.fk_payment)
        .where(db.PaymentService.fk_service == record.ID_service).limit(1)) is not None):
        raise ValueError("Нельзя удалить услугу, связанную с проживанием или платежом")
    if table == "payments":
        session.query(db.PaymentService).filter_by(fk_payment=record.ID_payment).delete()
    session.delete(record)


def _service_payload(service):
    return {
        "id": service.ID_service, "name": service.name.strip(),
        "type": (service.type_services or "").strip(),
        "description": (service.discription or "").strip(),
        "cost": format(service.cost.normalize(), 'f') if service.cost is not None else None,
    }


def _service_fields(payload, creating=False):
    fields = {}
    for key, column, limit in (("name", "name", 30), ("type", "type_services", 30), ("description", "discription", 100)):
        if key not in payload and not (creating and key == "name"):
            continue
        value = payload.get(key, "")
        if not isinstance(value, str) or len(value.strip()) > limit:
            raise ValueError(f"Поле {key}: не более {limit} символов")
        if key == "name" and not value.strip():
            raise ValueError("Укажите название услуги")
        fields[column] = value.strip() or None
    if "cost" in payload:
        value = payload["cost"]
        try:
            price = None if value in (None, "") else Decimal(str(value))
            if price is not None and (not price.is_finite() or not 0 <= price < 10**12 or price != price.quantize(Decimal('0.01'))):
                raise ValueError
        except (ValueError, ArithmeticError) as error:
            raise ValueError("Укажите неотрицательную стоимость с точностью до копеек") from error
        fields["cost"] = price
    return fields


def _catalog_availability(session):
    today = timezone.localdate()
    beds = {}
    for room_id, bed_id in session.execute(select(db.Bed.fk_room, db.Bed.ID_bed)
        .join(db.Room, db.Room.ID_room == db.Bed.fk_room)
        .where(db.Bed.number_bed <= db.Room.count_bed)):
        beds.setdefault(room_id, {})[bed_id] = []
    calendars = {bed_id: blocks for room in beds.values() for bed_id, blocks in room.items()}
    bookings = select(db.Booking.fk_bed, db.Booking.date_start_bookig, db.Booking.date_finish_booking).where(
        _booking_is_active(), db.Booking.date_finish_booking > today,
    )
    stays = select(db.Booking.fk_bed, func.date(db.Settlement.date_start_settlement), func.date(db.Settlement.date_finish_settlement)).join(
        db.Settlement, db.Settlement.fk_booking == db.Booking.ID_booking,
    ).where(or_(db.Settlement.date_finish_settlement.is_(None), func.date(db.Settlement.date_finish_settlement) > today))
    for query in (bookings, stays):
        for bed_id, start, finish in session.execute(query):
            if bed_id in calendars:
                calendars[bed_id].append([str(start), str(finish) if finish is not None else None])
    # Only anonymous blocked intervals leave the server, not guest or booking IDs.
    return {"today": today.isoformat(), "rooms": {room_id: list(room.values()) for room_id, room in beds.items()}}


@ensure_csrf_cookie
def api_database(request):
    if request.method != "GET":
        return JsonResponse({"detail": "Метод не поддерживается"}, status=405)
    with Session() as session:
        rooms = [_room_payload(room, session) for room in session.scalars(select(db.Room).order_by(db.Room.number_room))]
        bookings = [_booking_payload(booking, session) for booking in session.scalars(select(db.Booking).order_by(db.Booking.ID_booking.desc()))]
        availability = _catalog_availability(session)
        if _api_admin(request):
            free_places = _free_places_today(session)
            for room in rooms:
                room["available_places"] = free_places.get(room["id"], 0)
            guests = [_guest_payload(guest, session, True) for guest in session.scalars(select(db.Guest).order_by(db.Guest.ID_guest))]
            contragents = [_contragent_payload(item, session) for item in session.scalars(select(db.Contragent).order_by(db.Contragent.ID_contragent))]
            agents = [{"id": item.ID_agent, "name": item.FIO.strip(), "title": item.contact_title.strip(), "phone": (item.contact_phone or "").strip()} for item in session.scalars(select(db.Agent).order_by(db.Agent.ID_agent))]
            requisites = [{"id": item.ID_requisites, "company": item.fk_contragent, "account": item.requisites_score.strip(), "bik": item.BIK.strip(), "correspondent_account": item.correspondent_scope.strip(), "bank": (item.name_bank or "").strip()} for item in session.scalars(select(db.Requisites).order_by(db.Requisites.ID_requisites))]
            payments = [_payment_payload(payment, session) for payment in session.scalars(select(db.Payment).order_by(db.Payment.ID_payment.desc()))]
            services = [_service_payload(service) for service in session.scalars(select(db.Service).order_by(db.Service.ID_service))]
            payment_payees = {}
            for payee, company in session.execute(select(db.Payee, db.Contragent.company_name)
                .outerjoin(db.Contragent, db.Contragent.ID_contragent == db.Payee.fk_contragent).order_by(db.Payee.ID_payee)):
                payment_payees.setdefault(payee.fk_guest, []).append({
                    "id": payee.ID_payee,
                    "label": company.strip() if payee.is_contragent and company else "Гость",
                })
            payable_bookings = set(session.scalars(select(db.Settlement.fk_booking)))
            for booking in bookings:
                booking["payment_payees"] = payment_payees.get(booking["guest_id"], []) if booking["id"] in payable_bookings else []
        else:
            guests, payments, contragents, agents, requisites, services = [], [], [], [], [], []
            bookings = [{key: booking[key] for key in ("room_id", "check_in", "check_out", "status")} for booking in bookings]
    return JsonResponse({"rooms": rooms, "availability": availability, "guests": guests, "bookings": bookings, "payments": payments, "services": services, "contragents": contragents, "agents": agents, "requisites": requisites, "is_admin": bool(_api_admin(request))})


@ensure_csrf_cookie
def api_public_booking(request):
    if request.method != "POST":
        return JsonResponse({"detail": "Метод не поддерживается"}, status=405)
    payload = _parse_json(request)
    if not isinstance(payload, dict):
        return JsonResponse({"detail": "Ожидается JSON"}, status=400)
    try:
        room_id = int(payload["room_id"])
        guests_count = payload.get("guests_count", 1)
        if isinstance(guests_count, str) and guests_count.isdecimal():
            guests_count = int(guests_count)
        start = date.fromisoformat(payload["check_in"])
        finish = date.fromisoformat(payload["check_out"])
        if type(guests_count) is not int or guests_count < 1 or finish <= start:
            raise ValueError("Проверьте даты и количество гостей")
        legacy_request = "guests" not in payload
        cards = payload.get("guests")
        if legacy_request:
            if guests_count != 1:
                raise ValueError("Для каждого гостя требуется отдельная карточка")
            legacy_card = dict(payload)
            legacy_card.setdefault("date_born", "1900-01-01")
            legacy_card.setdefault("seria_pasport", "0000")
            legacy_card.setdefault("number_pasport", uuid4().hex[:6])
            legacy_card.setdefault("who_gave", "Онлайн-заявка")
            legacy_card.setdefault("date_issue", date.today().isoformat())
            legacy_card.setdefault("registration", "Не указана")
            legacy_card.setdefault("citizenship", "Не указано")
            cards = [legacy_card]
        if not isinstance(cards, list) or len(cards) != guests_count:
            raise ValueError("Количество карточек должно совпадать с количеством гостей")
        normalized_cards = []
        identities = set()
        for index, card in enumerate(cards, 1):
            if not isinstance(card, dict):
                raise ValueError(f"Карточка гостя {index} должна быть объектом")
            try:
                fields = _guest_fields(card, creating=True)
            except (ValueError, TypeError) as error:
                raise ValueError(f"Карточка гостя {index}: {error}") from error
            if not fields.get("contact_phone"):
                raise ValueError(f"Карточка гостя {index}: укажите телефон")
            comment = card.get("comment")
            if comment is not None and not isinstance(comment, str):
                raise ValueError(f"Карточка гостя {index}: комментарий должен быть строкой")
            identity = (fields["seria_pasport"], fields["number_pasport"])
            if not legacy_request and any(len(value) != length or not value.isascii() or not value.isdecimal()
                                          for value, length in zip(identity, (4, 6))):
                raise ValueError(f"Карточка гостя {index}: введите 4 цифры серии и 6 цифр номера паспорта")
            if identity in identities:
                raise ValueError(f"Карточка гостя {index}: эти паспортные данные уже указаны")
            identities.add(identity)
            normalized_cards.append((fields, (comment or "").strip()))
        with Session() as session, session.begin():
            _reserve_booking_write(session)
            room = session.get(db.Room, room_id)
            if not room:
                return JsonResponse({"detail": "Комната не найдена"}, status=404)
            free_beds = _available_beds_in_session(session, start, finish, room_id)
            if len(free_beds) < guests_count:
                raise _BookingConflict("На выбранные даты недостаточно свободных мест для всех гостей")
            bookings = []
            for bed, (fields, comment) in zip(free_beds, normalized_cards):
                guest = db.Guest(**fields)
                session.add(guest)
                session.flush()
                if comment:
                    session.add(db.GuestExtra(fk_guest=guest.ID_guest, comment=comment[:1000]))
                booking = db.Booking(fk_guest=guest.ID_guest, fk_bed=bed.ID_bed,
                    date_start_bookig=start, date_finish_booking=finish,
                    status="Новая онлайн-заявка", comment=comment[:500])
                session.add(booking)
                bookings.append(booking)
            session.flush()
            return JsonResponse({"status": "ok", "booking_id": bookings[0].ID_booking, "booking_ids": [item.ID_booking for item in bookings], "guests_count": guests_count})
    except _BookingConflict as error:
        return JsonResponse({"detail": str(error)}, status=409)
    except IntegrityError:
        return JsonResponse({"detail": "Не удалось сохранить бронирование"}, status=400)
    except (KeyError, TypeError, ValueError) as error:
        return JsonResponse({"detail": str(error)}, status=400)


def _api_admin(request):
    return request.user.is_authenticated and request.user.is_active and request.user.is_superuser


def _api_error(message, status=400):
    return JsonResponse({"detail": message}, status=status)


def _export_database(session):
    workbook = Workbook(write_only=True)
    for table in db.Base.metadata.sorted_tables:
        sheet = workbook.create_sheet(table.name)
        sheet.append(list(table.columns.keys()))
        for row in session.execute(select(table).order_by(*table.primary_key.columns)):
            cells = []
            for value in row:
                # Excel numbers lose precision past 15 digits; retain exact values as text.
                if isinstance(value, (Decimal, date)) or (type(value) is int and abs(value) >= 10**15):
                    value = str(value)
                if isinstance(value, str):
                    cell = WriteOnlyCell(sheet, value=value)
                    cell.data_type = "s"  # Never interpret CRM text as an Excel formula.
                    value = cell
                cells.append(value)
            sheet.append(cells)
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def _import_cell(column, cell):
    value = cell.value
    if cell.data_type in {"f", "e"}:
        raise ValueError("Формулы и ошибки Excel не допускаются")
    kind = column.type
    if value is None:
        if isinstance(kind, String) and cell.data_type == "inlineStr":
            return ""
        if column.nullable:
            return None
        raise ValueError("Обязательное поле пусто")
    if isinstance(kind, Boolean):
        if type(value) is bool:
            return value
        if type(value) is int and value in (0, 1):
            return bool(value)
    elif isinstance(kind, Integer):
        if type(value) in (int, str):
            return int(value)
    elif isinstance(kind, Numeric):
        if type(value) in (int, float, str):
            number = Decimal(str(value))
            if number.is_finite():
                return number
    elif isinstance(kind, DateTime):
        if isinstance(value, datetime) and value.tzinfo is None:
            return value
        if isinstance(value, str):
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is None:
                return parsed
    elif isinstance(kind, Date):
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            return date.fromisoformat(value)
    elif isinstance(kind, String) and isinstance(value, str):
        return value
    raise ValueError("Неподходящий тип значения")


def _read_database_workbook(upload, tables):
    if not upload or not upload.name.lower().endswith(".xlsx") or upload.size > 10 * 1024 * 1024:
        raise ValueError("Выберите файл .xlsx размером до 10 МБ")
    with ZipFile(upload) as archive:
        if sum(entry.file_size for entry in archive.infolist()) > 80 * 1024 * 1024:
            raise ValueError("Содержимое книги Excel слишком большое")
    upload.seek(0)
    workbook = load_workbook(upload, read_only=True, keep_links=False)
    try:
        expected_sheets = {table.name for table in tables}
        workbook_sheets = set(workbook.sheetnames)
        if not expected_sheets - {"FinanceTax", "PaymentService"} <= workbook_sheets <= expected_sheets:
            raise ValueError("Листы не соответствуют базе CRM. Используйте файл, полученный экспортом.")
        records = {}
        total_rows = 0
        for table in tables:
            if table.name not in workbook.sheetnames:  # Older exports may omit optional tables.
                continue
            sheet = workbook[table.name]
            columns = list(table.columns)
            sheet.reset_dimensions()
            rows = sheet.iter_rows()
            header = list(next(rows, ()))
            header_names = [cell.value for cell in header]
            if table.name == "Bed" and header_names == list(table.columns.keys())[:-1]:
                columns = columns[:-1]  # Older exports predate the optional bed type.
            elif header_names != list(table.columns.keys()):
                raise ValueError(f"Лист {table.name}: неверные названия или порядок столбцов")
            records[table.name] = []
            for index, row in enumerate(rows, 2):
                if index > 100001:
                    raise ValueError(f"Лист {table.name}: слишком много строк")
                if not any(cell.value is not None or cell.data_type == "inlineStr" for cell in row):
                    continue
                total_rows += 1
                if total_rows > 100000:
                    raise ValueError("В книге более 100 000 записей")
                if len(row) > len(columns):
                    raise ValueError(f"Лист {table.name}, строка {index}: лишние столбцы")
                cells = list(row)
                cells.extend([EMPTY_CELL] * (len(columns) - len(cells)))
                record = {}
                for column, cell in zip(columns, cells):
                    try:
                        record[column.name] = _import_cell(column, cell)
                    except (ValueError, ArithmeticError) as error:
                        raise ValueError(f"Лист {table.name}, строка {index}, поле {column.name}: {error}") from error
                if table.name == "FinanceTax" and (record["month"].day != 1 or not 0 <= record["amount_kopecks"] < 10**14):
                    raise ValueError(f"Лист FinanceTax, строка {index}: неверный месяц или сумма налога")
                records[table.name].append(record)
        return records, total_rows
    finally:
        workbook.close()


def _sync_postgres_sequences(session, tables):
    """Advance PostgreSQL serial sequences after explicit-ID bulk import."""
    for table in tables:
        pk_cols = list(table.primary_key.columns)
        if len(pk_cols) != 1:
            continue
        pk_col = pk_cols[0]
        if not isinstance(pk_col.type, Integer):
            continue
        seq_name = session.execute(
            text("SELECT pg_get_serial_sequence(:table_name, :col_name)"),
            {"table_name": f'"{table.name}"', "col_name": pk_col.name},
        ).scalar()
        if seq_name:
            session.execute(
                text(
                    f'SELECT setval(:seq_name, COALESCE((SELECT MAX("{pk_col.name}") FROM "{table.name}"), 1), '
                    f'(SELECT COUNT(*) > 0 FROM "{table.name}"))'
                ),
                {"seq_name": seq_name},
            )


@csrf_protect
def api_admin_database_operation(request, action):
    if request.method != "POST":
        return _api_error("Метод не поддерживается", 405)
    if not _api_admin(request):
        return _api_error("Требуется авторизация администратора", 403)
    if action not in {"reset", "export", "import"}:
        return _api_error("Операция не найдена", 404)
    password = request.POST.get("password", "")
    if not password or not request.user.check_password(password):
        return _api_error("Неверный пароль администратора", 403)

    tables = db.Base.metadata.sorted_tables
    if action == "export":
        with Session() as session, session.begin():
            if session.get_bind().dialect.name == "sqlite":
                session.execute(text("BEGIN"))  # Consistent read snapshot across SQLite tables.
            output = _export_database(session)
        response = FileResponse(output, as_attachment=True, filename=f"hostelcrm-{timezone.localdate()}.xlsx")
        response["Cache-Control"] = "no-store"
        return response

    try:
        records, total = _read_database_workbook(request.FILES.get("workbook"), tables) if action == "import" else ({}, 0)
        with Session() as session, session.begin():
            for table in reversed(tables):
                session.execute(table.delete())
            for table in tables:
                if records.get(table.name):
                    session.execute(table.insert(), records[table.name])
            dialect_name = session.get_bind().dialect.name
            if dialect_name == "sqlite":
                if session.execute(text("PRAGMA foreign_key_check")).first() is not None:
                    raise ValueError("В книге есть ссылки на отсутствующие записи")
            elif dialect_name == "postgresql":
                _sync_postgres_sequences(session, tables)
    except (BadZipFile, InvalidFileException, DefusedXmlException, ParseError, KeyError, OSError):
        return _api_error("Не удалось прочитать файл Excel. Данные не изменены.")
    except (IntegrityError, OverflowError):
        return _api_error("В книге нарушены ограничения базы данных. Данные не изменены.")
    except ValueError as error:
        return _api_error(str(error))
    return JsonResponse({"status": "ok", "imported": total})


def _finance_bounds(data, today):
    period = data.get("period", "month")
    year = int(data.get("year") or today.year)
    if not 1 <= year <= 9998:
        raise ValueError("Укажите корректный год")
    if period == "month":
        month = int(data.get("month") or today.month)
        months = 1
    elif period == "quarter":
        quarter = int(data.get("quarter") or (today.month - 1) // 3 + 1)
        if not 1 <= quarter <= 4:
            raise ValueError("Укажите квартал от 1 до 4")
        month, months = (quarter - 1) * 3 + 1, 3
    elif period == "year":
        month, months = 1, 12
    else:
        raise ValueError("Неизвестный тип периода")
    start = date(year, month, 1)
    months_in_period = [date(year + (month - 1 + i) // 12, (month - 1 + i) % 12 + 1, 1) for i in range(months + 1)]
    return start, months_in_period[-1], months_in_period[:-1]


def _finance_day_boundary(day):
    return timezone.make_aware(datetime.combine(day, datetime.min.time())).astimezone(timezone.get_fixed_timezone(0)).replace(tzinfo=None)


def _finance_guest_counts(session, start, finish):
    # SQLite stores the settlement timestamps without a zone; defaults are UTC.
    now = timezone.now().replace(tzinfo=None)
    today = timezone.localdate()
    period_start, period_end = _finance_day_boundary(start), _finance_day_boundary(finish)
    records = select(db.Booking, db.Settlement).outerjoin(db.Settlement).where(or_(
        db.Settlement.ID_settlement.is_not(None),
        func.trim(db.Booking.status).in_(["Заселен", "Завершена"]),
    ))
    during, current = set(), set()
    for booking, stay in session.execute(records):
        if stay:
            began, ended = stay.date_start_settlement, stay.date_finish_settlement
            if began <= now and (ended is None or now < ended):
                current.add(booking.fk_guest)
            if began <= now and began < period_end and (ended is None or ended > period_start):
                during.add(booking.fk_guest)
        elif booking.date_start_bookig <= today:
            status = booking.status.strip()
            if status == "Заселен" and today < booking.date_finish_booking:
                current.add(booking.fk_guest)
            if booking.date_start_bookig < finish and booking.date_finish_booking > start:
                during.add(booking.fk_guest)
    return len(during), len(current)


@csrf_protect
def api_admin_finance_report(request):
    if not _api_admin(request):
        return _api_error("Требуется авторизация администратора", 403)
    if request.method not in {"GET", "PATCH"}:
        return _api_error("Метод не поддерживается", 405)
    try:
        if request.method == "PATCH":
            payload = _parse_json(request)
            month = date.fromisoformat(payload["month"] + "-01")
            value = payload["amount"]
            amount = None if value == "" else Decimal(str(value))
            if amount is not None and (not amount.is_finite() or not 0 <= amount < 10**12 or amount != amount.quantize(Decimal('0.01'))):
                raise ValueError("Введите неотрицательную сумму налога с точностью до копеек")
            with Session() as session, session.begin():
                _reserve_booking_write(session)
                entry = session.get(db.FinanceTax, month)
                if amount is None:
                    if entry is not None:
                        session.delete(entry)
                elif entry is None:
                    session.add(db.FinanceTax(month=month, amount_kopecks=int(amount * 100)))
                else:
                    entry.amount_kopecks = int(amount * 100)
            return JsonResponse({"status": "ok"})

        start, finish, months = _finance_bounds(request.GET, timezone.localdate())
        with Session() as session:
            payments = session.execute(select(db.Payment.summ, db.Payment.status).where(
                db.Payment.date_pay >= _finance_day_boundary(start),
                db.Payment.date_pay < _finance_day_boundary(finish),
            ))
            income = refunds = Decimal('0')
            paid_count = refund_count = 0
            for amount, status in payments:
                status = (status or "").strip()
                if status in {"Оплачено", "Возврат"}:
                    if status == "Возврат" or amount < 0:
                        refunds += abs(amount)
                        refund_count += 1
                    else:
                        income += amount
                        paid_count += 1
            guests, current = _finance_guest_counts(session, start, finish)
            taxes = {entry.month: entry.amount_kopecks for entry in session.scalars(select(db.FinanceTax).where(
                db.FinanceTax.month >= start, db.FinanceTax.month < finish,
            ))}
        return JsonResponse({
            "start": start.isoformat(), "finish": finish.isoformat(),
            "income": str(income), "refunds": str(refunds), "net": str(income - refunds),
            "paid_count": paid_count, "refund_count": refund_count, "guests": guests, "current_guests": current,
            "tax": str(Decimal(sum(taxes.values())) / 100) if taxes else None,
            "tax_months": [{"month": month.isoformat()[:7], "amount": str(Decimal(taxes[month]) / 100) if month in taxes else None} for month in months],
        })
    except (KeyError, TypeError, ValueError, ArithmeticError) as error:
        return _api_error(str(error) or "Проверьте период и сумму налога")


@csrf_protect
def api_admin_placement(request):
    if not _api_admin(request):
        return _api_error("Требуется авторизация администратора", 403)
    if request.method not in {"GET", "PATCH"}:
        return _api_error("Метод не поддерживается", 405)
    try:
        if request.method == "PATCH":
            data = _parse_json(request)
            bed_type = data["bed_type"]
            if not isinstance(bed_type, str) or len(bed_type.strip()) > 40:
                raise ValueError("Тип кровати должен содержать не более 40 символов")
            with Session() as session, session.begin():
                bed = session.get(db.Bed, int(data["bed_id"]))
                if bed is None:
                    return _api_error("Кровать не найдена", 404)
                bed.bed_type = bed_type.strip() or None
            return JsonResponse({"status": "ok"})

        room_id = int(request.GET["room_id"])
        today = timezone.localdate()
        start = date.fromisoformat(request.GET["start"]) if request.GET.get("start") else today
        finish = date.fromisoformat(request.GET["finish"]) if request.GET.get("finish") else start + timedelta(days=1)
        if finish <= start:
            raise ValueError("Конец периода должен быть позже начала")
        start_iso, finish_iso = start.isoformat(), finish.isoformat()
        today_iso = today.isoformat()
        with Session() as session:
            room = session.get(db.Room, room_id)
            if room is None:
                return _api_error("Комната не найдена", 404)
            beds = {bed.ID_bed: {
                "id": bed.ID_bed, "number": bed.number_bed, "type": bed.bed_type,
                "assignable": bed.number_bed <= room.count_bed, "bookings": [], "today": [],
            } for bed in session.scalars(select(db.Bed).where(db.Bed.fk_room == room_id).order_by(db.Bed.number_bed))}
            rows = session.execute(
                select(db.Booking, db.Guest.FIO, db.Settlement)
                .join(db.Guest, db.Booking.fk_guest == db.Guest.ID_guest)
                .outerjoin(db.Settlement, db.Settlement.fk_booking == db.Booking.ID_booking)
                .where(db.Booking.fk_bed.in_(beds))
                .order_by(db.Booking.date_start_bookig, db.Booking.ID_booking)
            )
            for booking, name, stay in rows:
                planned_start = booking.date_start_bookig.isoformat()
                planned_end = booking.date_finish_booking.isoformat()
                actual_start = stay.date_start_settlement.date().isoformat() if stay else None
                actual_end = stay.date_finish_settlement.date().isoformat() if stay and stay.date_finish_settlement else None
                status = (booking.status or "Новая онлайн-заявка").strip()
                item = {
                    "id": booking.ID_booking, "guest_id": booking.fk_guest, "guest": name.strip(),
                    "start": planned_start, "finish": planned_end, "status": status,
                    "actual_start": actual_start, "actual_finish": actual_end,
                    "editable": stay is None and _booking_is_active_for_status(status) and booking.date_finish_booking > today,
                    "movable": (stay is None and _booking_is_active_for_status(status) and booking.date_finish_booking > today)
                        or bool(actual_start and actual_start <= today_iso and actual_end is None),
                }
                if (planned_start < finish_iso and planned_end > start_iso) or (
                    actual_start and actual_start < finish_iso and (actual_end is None or actual_end > start_iso)
                ):
                    beds[booking.fk_bed]["bookings"].append(item)
                actual_today = actual_start and actual_start <= today_iso and (actual_end is None or actual_end > today_iso)
                planned_today = not stay and planned_start <= today_iso < planned_end and _booking_is_active_for_status(status)
                if actual_today or planned_today:
                    beds[booking.fk_bed]["today"].append({"guest": item["guest"], "present": bool(actual_today or status == "Заселен")})
        return JsonResponse({"beds": list(beds.values()), "today": today_iso, "start": start_iso, "finish": finish_iso})
    except (KeyError, TypeError, ValueError) as error:
        return _api_error(str(error))


@ensure_csrf_cookie
def api_admin_available_beds(request):
    if request.method != "GET":
        return _api_error("Метод не поддерживается", 405)
    if not _api_admin(request):
        return _api_error("Требуется авторизация администратора", 403)
    try:
        room_id = int(request.GET["room_id"]) if request.GET.get("room_id") else None
        start = date.fromisoformat(request.GET["check_in"])
        finish = date.fromisoformat(request.GET["check_out"])
        if finish <= start:
            raise ValueError("Дата выезда должна быть позже даты заезда")
        booking_id = int(request.GET["booking_id"]) if request.GET.get("booking_id") else None
        with Session() as session:
            if room_id is not None and not session.get(db.Room, room_id):
                return _api_error("Комната не найдена", 404)
            if booking_id is not None and not session.get(db.Booking, booking_id):
                return _api_error("Бронирование не найдено", 404)
            beds = _available_beds_in_session(session, start, finish, room_id, booking_id)
            if room_id is not None:
                return JsonResponse({"beds": [{"id": bed.ID_bed, "number": bed.number_bed} for bed in beds]})
            beds_by_room = {}
            for bed in beds:
                beds_by_room.setdefault(bed.fk_room, []).append({"id": bed.ID_bed, "number": bed.number_bed})
            return JsonResponse({"beds_by_room": beds_by_room})
    except (KeyError, TypeError, ValueError) as error:
        return _api_error(str(error))


@ensure_csrf_cookie
def api_admin_table(request, table):
    if not _api_admin(request):
        return _api_error("Требуется авторизация администратора", 403)
    if table not in {"rooms", "guests", "bookings", "payments", "services", "agents", "requisites", "contragents"}:
        return _api_error("Неизвестный раздел", 404)
    try:
        payload, image_files = _record_payload(request, table)
        with Session() as session, session.begin():
            if table == "guests":
                if request.method == "POST":
                    data = payload or {}
                    guest = db.Guest(**_guest_fields(data, creating=True))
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
                    image_urls = _room_image_urls(image_files) or data.get("images", [])
                    if not isinstance(image_urls, list) or any(not isinstance(url, str) for url in image_urls):
                        raise ValueError("Поле images должно быть списком ссылок")
                    catalog = db.RoomCatalog(
                        fk_room=room.ID_room,
                        title=str(data.get("title", f"Комната №{room.number_room}"))[:2000],
                        category=str(data.get("category", "Размещение"))[:2000],
                        description=str(data.get("description", ""))[:2000] or None,
                        image_url=next((url.strip()[:2000] for url in image_urls if url.strip()), None),
                    )
                    session.add(catalog)
                    session.add_all(
                        db.RoomImage(fk_room=room.ID_room, image_url=url.strip()[:2000], position=position)
                        for position, url in enumerate(image_urls)
                        if url.strip()
                    )
                    for number in range(1, room.count_bed + 1):
                        session.add(db.Bed(fk_room=room.ID_room, number_bed=number))
                    return JsonResponse(_room_payload(room, session), status=201)
            elif table == "bookings" and request.method == "POST":
                _reserve_booking_write(session)
                data = payload or {}
                start = date.fromisoformat(data["check_in"])
                finish = date.fromisoformat(data["check_out"])
                if finish <= start:
                    raise ValueError("Дата выезда должна быть позже даты заезда")
                bed_id = int(data["bed_id"])
                guest_id = int(data["guest_id"])
                status = str(data.get("status", "Подтверждена"))
                if not session.get(db.Guest, guest_id):
                    raise ValueError("Гость не найден")
                bed = session.get(db.Bed, bed_id)
                if not bed or bed.fk_room != int(data["room_id"]):
                    raise ValueError("Койко-место не принадлежит выбранной комнате")
                if bed.ID_bed not in {item.ID_bed for item in _available_beds_in_session(session, start, finish, bed.fk_room)}:
                    raise _BookingConflict("Выбранное койко-место уже занято на эти даты")
                booking = db.Booking(fk_guest=guest_id, fk_bed=bed.ID_bed, date_start_bookig=start, date_finish_booking=finish, status=status)
                session.add(booking)
                session.flush()
                return JsonResponse(_booking_payload(booking, session), status=201)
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
            elif table == "services" and request.method == "POST":
                service = db.Service(**_service_fields(payload, creating=True))
                session.add(service)
                session.flush()
                return JsonResponse(_service_payload(service), status=201)
            elif table == "payments" and request.method == "POST":
                _reserve_booking_write(session)
                booking = session.get(db.Booking, int(payload["booking_id"]))
                payee = session.get(db.Payee, int(payload["payee_id"]))
                if booking is None or booking.Settlement is None or payee is None or payee.fk_guest != booking.fk_guest:
                    raise ValueError("Выберите бронь с записью о проживании и её плательщика")
                payment = db.Payment(fk_stay=booking.Settlement.ID_settlement, fk_payee=payee.ID_payee)
                _update_payment(payment, {key: payload[key] for key in ("amount", "method", "status")}, session)
                session.add(payment)
                session.flush()
                if "service_ids" in payload:
                    _update_payment(payment, {"service_ids": payload["service_ids"]}, session)
                return JsonResponse(_payment_payload(payment, session), status=201)
            else:
                raise ValueError("Операция не поддерживается")
    except _BookingConflict as error:
        return _api_error(str(error), 409)
    except (KeyError, TypeError, ValueError, IntegrityError, MultiPartParserError) as error:
        return _api_error(str(error))


@ensure_csrf_cookie
def api_admin_record(request, table, object_id):
    if not _api_admin(request):
        return _api_error("Требуется авторизация администратора", 403)
    entity_map = {"rooms": db.Room, "guests": db.Guest, "bookings": db.Booking, "payments": db.Payment, "services": db.Service, "agents": db.Agent, "requisites": db.Requisites, "contragents": db.Contragent}
    entity = entity_map.get(table)
    if not entity or request.method not in {"PATCH", "DELETE"}:
        return _api_error("Операция не поддерживается", 400)
    try:
        payload, image_files = _record_payload(request, table)
        with Session() as session, session.begin():
            if table == "payments" or (table == "services" and request.method == "DELETE") or (table == "bookings" and request.method == "PATCH"):
                _reserve_booking_write(session)
            record = session.get(entity, object_id)
            if not record: return _api_error("Запись не найдена", 404)
            if request.method == "DELETE":
                if table == "guests":
                    try:
                        _delete_guest(record, session)
                    except ValueError as error:
                        return _api_error(str(error), 409)
                elif table in {"payments", "services"}:
                    try:
                        _delete_payment_or_service(table, record, session)
                    except ValueError as error:
                        return _api_error(str(error), 409)
                else:
                    session.delete(record)
                return JsonResponse({"status": "ok"})
            if table == "services":
                for field, value in _service_fields(payload).items():
                    setattr(record, field, value)
                session.flush()
                return JsonResponse(_service_payload(record))
            if table == "bookings":
                new_start = date.fromisoformat(payload["check_in"]) if "check_in" in payload else record.date_start_bookig
                new_finish = date.fromisoformat(payload["check_out"]) if "check_out" in payload else record.date_finish_booking
                new_status = str(payload["status"]) if "status" in payload else record.status
                if new_finish <= new_start:
                    raise ValueError("Дата выезда должна быть позже даты заезда")
                if "guest_id" in payload and not session.get(db.Guest, int(payload["guest_id"])):
                    raise ValueError("Гость не найден")
                new_bed = session.get(db.Bed, int(payload["bed_id"])) if "bed_id" in payload else session.get(db.Bed, record.fk_bed)
                if not new_bed:
                    raise ValueError("Койко-место не найдено")
                room_id = int(payload.get("room_id", new_bed.fk_room))
                if new_bed.fk_room != room_id:
                    raise ValueError("Койко-место не принадлежит выбранной комнате")
                assignment_changed = (new_bed.ID_bed != record.fk_bed or new_start != record.date_start_bookig
                    or new_finish != record.date_finish_booking
                    or ("guest_id" in payload and int(payload["guest_id"]) != record.fk_guest))
                availability_start, availability_finish = new_start, new_finish
                if assignment_changed and record.Settlement:
                    stay = record.Settlement
                    if (stay.date_finish_settlement is not None or new_bed.ID_bed == record.fk_bed
                        or new_start != record.date_start_bookig or new_finish != record.date_finish_booking
                        or int(payload.get("guest_id", record.fk_guest)) != record.fk_guest):
                        raise _BookingConflict("У проживания можно перенести только место, пока гость не выехал")
                    availability_start = min(new_start, stay.date_start_settlement.date())
                    availability_finish = date.max  # No actual departure is recorded yet.
                if "placement_move" in payload:
                    if record.fk_bed != int(payload["placement_move"]):
                        raise _BookingConflict("Место брони уже изменилось. Обновите схему")
                    if not record.Settlement and (not _booking_is_active_for_status(record.status) or record.date_finish_booking <= timezone.localdate()):
                        raise _BookingConflict("Эту бронь нельзя перенести")
                if assignment_changed or _booking_is_active_for_status(new_status):
                    free_beds = _available_beds_in_session(session, availability_start, availability_finish, room_id, record.ID_booking)
                    if new_bed.ID_bed not in {bed.ID_bed for bed in free_beds}:
                        raise _BookingConflict("Выбранное койко-место уже занято на эти даты")
                record.fk_bed = new_bed.ID_bed
                if "guest_id" in payload:
                    record.fk_guest = int(payload["guest_id"])
                record.date_start_bookig = new_start
                record.date_finish_booking = new_finish
                record.status = new_status
                if "comment" in payload:
                    record.comment = str(payload["comment"])[:500]
                session.flush()
                return JsonResponse(_booking_payload(record, session))
            if table == "guests":
                for field, value in _guest_fields(payload).items():
                    setattr(record, field, value)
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
                if image_files or "images" in payload:
                    image_urls = _room_image_urls(image_files) or payload["images"]
                    if not isinstance(image_urls, list) or any(not isinstance(url, str) for url in image_urls):
                        raise ValueError("Поле images должно быть списком ссылок")
                    session.query(db.RoomImage).filter(db.RoomImage.fk_room == record.ID_room).delete(synchronize_session=False)
                    session.add_all(
                        db.RoomImage(fk_room=record.ID_room, image_url=url.strip()[:2000], position=position)
                        for position, url in enumerate(image_urls)
                        if url.strip()
                    )
                    catalog.image_url = next((url.strip()[:2000] for url in image_urls if url.strip()), None)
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
                _update_payment(record, payload, session)
                return JsonResponse(_payment_payload(record, session))
    except _BookingConflict as error:
        return _api_error(str(error), 409)
    except (KeyError, TypeError, ValueError, IntegrityError, MultiPartParserError) as error:
        return _api_error(str(error))


@ensure_csrf_cookie
def simple_page(request):
    return render(request, "simple.html", {"canonical_url": request.build_absolute_uri(reverse("home"))})


def site_map(request):
    return render(request, "pages/sitemap.html")


def sitemap_xml(request):
    urlset = Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for page in ("home", "site_map"):
        SubElement(SubElement(urlset, "url"), "loc").text = request.build_absolute_uri(reverse(page))
    return HttpResponse(tostring(urlset, encoding="utf-8", xml_declaration=True), content_type="application/xml")


def robots_txt(request):
    sitemap = request.build_absolute_uri(reverse("sitemap_xml"))
    return HttpResponse(f"User-agent: *\nAllow: /\n\nSitemap: {sitemap}\n", content_type="text/plain; charset=utf-8")


def home(request):
    return render(request, "pages/home.html", {"rooms": _room_rows(), "booking_done": request.GET.get("booking") == "ok"})


def login_view(request):
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        wants_json = request.headers.get("Accept") == "application/json"
        if wants_json and (user is None or not user.is_superuser):
            return _api_error("Неверный логин или пароль администратора", 403)
        if user is not None:
            login(request, user)
            if wants_json:
                return JsonResponse({"is_admin": True})
            return redirect("admin_dashboard" if user.is_superuser else "home")
        messages.error(request, "Неверный логин или пароль.")
    return render(request, "pages/login.html")


def logout_view(request):
    logout(request)
    if request.method == "POST" and request.headers.get("Accept") == "application/json":
        return JsonResponse({"status": "ok"})
    return redirect("home")


def book_room(request):
    if request.method != "POST":
        return redirect("home")
    try:
        start = date.fromisoformat(request.POST["date_start"])
        finish = date.fromisoformat(request.POST["date_finish"])
        if finish <= start:
            raise ValueError("Дата выезда должна быть позже даты заезда.")
        guest = db.Guest(
            FIO=request.POST["FIO"].strip(),
            date_born=date(1900, 1, 1),
            seria_pasport=f"W{uuid4().hex[:3].upper()}",
            number_pasport=uuid4().hex[:6],
            who_gave="Онлайн-заявка",
            date_issue=date.today(),
            registration=request.POST.get("phone", "")[:100] or "Не указана",
            citizenship="Не указано",
            contact_phone=_guest_phone(request.POST.get("phone")),
        )
        with Session() as session, session.begin():
            _reserve_booking_write(session)
            available = _available_beds_in_session(session, start, finish)
            if not available:
                raise _BookingConflict("На выбранные даты нет свободных мест.")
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
        _, entity, _ = TABLES[table_key]
        try:
            with Session() as session, session.begin():
                if table_key in {"payments", "services"}:
                    _reserve_booking_write(session)
                record = session.get(entity, object_id)
                if record:
                    if table_key == "guests":
                        _delete_guest(record, session)
                    elif table_key in {"payments", "services"}:
                        _delete_payment_or_service(table_key, record, session)
                    else:
                        session.delete(record)
        except ValueError as error:
            messages.error(request, str(error))
    return redirect(f"/admin/?table={table_key}")
