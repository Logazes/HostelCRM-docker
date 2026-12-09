"""Запросы к БД хостела на SQLAlchemy 2.x.

Версия переделана под фактическую модель из файла queries.py.
Она НЕ создаёт собственные классы таблиц, а импортирует их из model.py:

    from model import Agent, Bed, Booking, Contract, Contragent, Guest,
        Payee, Payment, Room, Service, Settlement, Tarif

Поэтому файл должен находиться рядом с model.py либо model.py должен быть
доступен через PYTHONPATH.

Функции query_1--query_38 возвращают объект Select. Это позволяет:

    statement = query_3("Иван")
    rows = session.execute(statement).all()

Для удобства ниже также определены execute_query() и execute_scalars().

Важные особенности фактической схемы:
- Settlement не содержит отдельного статуса и плановых дат;
- Booking не содержит дату создания;
- нет журнала оказанных услуг, количества и даты оказания;
- нет прямой связи проживания с организацией-плательщиком;
- нет таблицы типов койко-мест;
- статусы не ограничены справочниками;
- запросы, которые невозможно выполнить достоверно по имеющейся схеме,
  явно завершаются NotImplementedError, а не используют выдуманные поля.

SQLite-специфичные функции julianday(), date() и strftime() сохранены,
поскольку именно они использовались в исходном queries.py.
"""

from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, exists, func, literal, or_, select, union_all
from sqlalchemy.orm import Session, aliased

from model import (
    Agent,
    Bed,
    Booking,
    Contract,
    Contragent,
    Guest,
    Payee,
    Payment,
    Room,
    Service,
    Settlement,
    Tarif,
)


# ---------------------------------------------------------------------------
# Вспомогательные функции
# ---------------------------------------------------------------------------


def _period(start, end):
    """Проверяет корректность полуоткрытого периода [start, end)."""
    if start >= end:
        raise ValueError("Начало периода должно быть раньше конца")


def _day(day: date):
    """Возвращает начало и конец календарного дня как datetime."""
    start = datetime.combine(day, time.min)
    return start, start + timedelta(days=1)


def _current(moment: datetime):
    """Условие текущего проживания для фактических дат Settlement."""
    return and_(
        Settlement.date_start_settlement <= moment,
        or_(
            Settlement.date_finish_settlement.is_(None),
            Settlement.date_finish_settlement > moment,
        ),
    )


def execute_query(session: Session, statement):
    """Выполняет Select и возвращает строки результата."""
    return session.execute(statement).all()


def execute_scalars(session: Session, statement):
    """Выполняет Select и возвращает ORM-объекты из первой колонки."""
    return session.scalars(statement).all()


# ---------------------------------------------------------------------------
# 1. Простые запросы и запросы по одной таблице
# ---------------------------------------------------------------------------


def query_1(day: date):
    """1. Гости, у которых фактическое начало Settlement приходится на день.

    В схеме нет плановой даты заселения, поэтому запрос показывает фактические
    начала проживаний, а не будущие заезды из бронирований.
    """
    start, end = _day(day)
    return (
        select(Guest, Settlement)
        .join(Booking, Booking.fk_guest == Guest.ID_guest)
        .join(Settlement, Settlement.fk_booking == Booking.ID_booking)
        .where(
            Settlement.date_start_settlement >= start,
            Settlement.date_start_settlement < end,
        )
    )


def query_2(day: date):
    """2. Гости, у которых фактическое окончание Settlement приходится на день."""
    start, end = _day(day)
    return (
        select(Guest, Settlement)
        .join(Booking, Booking.fk_guest == Guest.ID_guest)
        .join(Settlement, Settlement.fk_booking == Booking.ID_booking)
        .where(
            Settlement.date_finish_settlement >= start,
            Settlement.date_finish_settlement < end,
        )
    )


def query_3(value: str):
    """3. Поиск гостя по ФИО, телефону или паспортным данным."""
    return select(Guest).where(
        or_(
            Guest.FIO.icontains(value, autoescape=True),
            Guest.contact_phone.icontains(value, autoescape=True),
            Guest.seria_pasport.icontains(value, autoescape=True),
            Guest.number_pasport.icontains(value, autoescape=True),
            (Guest.seria_pasport + Guest.number_pasport).icontains(
                value.replace(" ", ""), autoescape=True
            ),
        )
    )


def query_4(day: date):
    """4. Бронирования, действующие на указанную дату."""
    return select(Booking).where(
        Booking.date_start_bookig <= day,
        Booking.date_finish_booking > day,
    )


def query_5(start: date, end: date):
    """5. Бронирования, начинающиеся в заданном интервале."""
    _period(start, end)
    return select(Booking).where(
        Booking.date_start_bookig >= start,
        Booking.date_start_bookig < end,
    )


def query_6(moment: datetime):
    """6. Гости, фактически проживающие на указанный момент."""
    return (
        select(Guest, Settlement)
        .join(Booking, Booking.fk_guest == Guest.ID_guest)
        .join(Settlement, Settlement.fk_booking == Booking.ID_booking)
        .where(_current(moment))
    )


def query_7(start: datetime, end: datetime):
    """7. Проживания, заканчивающиеся в выбранный период."""
    _period(start, end)
    return select(Settlement).where(
        Settlement.date_finish_settlement >= start,
        Settlement.date_finish_settlement < end,
    )


def query_8(settlement_id: int):
    """8. Дополнительные услуги за проживание.

    В фактической схеме нет журнала оказанных услуг, количества и даты
    оказания. Поле Settlement.fk_services не позволяет получить требуемую
    историю, поэтому запрос намеренно не выдаёт недостоверный результат.
    """
    raise NotImplementedError(
        "В модели нет журнала оказанных услуг, количества и даты оказания"
    )


def query_9(statuses=("не оплачено", "ожидается")):
    """9. Платежи с указанными неоплаченными статусами."""
    return select(Payment).where(Payment.status.in_(statuses))


def query_10(on_date: date):
    """10. Организации с договорами, истёкшими до указанной даты."""
    return (
        select(Contragent, Contract)
        .join(Contract, Contragent.fk_contact == Contract.ID_contract)
        .where(Contract.date_finish < on_date)
    )


def query_11(start: date, end: date):
    """11. Ближайшие бронирования с сортировкой по дате заезда."""
    return query_5(start, end).order_by(
        Booking.date_start_bookig,
        Booking.ID_booking,
    )


def query_12(start: datetime, end: datetime):
    """12. Выезды в периоде, отсортированные по дате и полному ФИО."""
    _period(start, end)
    return (
        select(Guest, Settlement)
        .join(Booking, Booking.fk_guest == Guest.ID_guest)
        .join(Settlement, Settlement.fk_booking == Booking.ID_booking)
        .where(
            Settlement.date_finish_settlement >= start,
            Settlement.date_finish_settlement < end,
        )
        .order_by(
            Settlement.date_finish_settlement,
            Guest.FIO,
            Guest.ID_guest,
        )
    )


def query_13(guest_id: int):
    """13. Платежи по проживаниям выбранного гостя, отсортированные по дате."""
    return (
        select(Payment)
        .join(Settlement, Payment.fk_stay == Settlement.ID_settlement)
        .join(Booking, Settlement.fk_booking == Booking.ID_booking)
        .where(Booking.fk_guest == guest_id)
        .order_by(Payment.date_pay, Payment.ID_payment)
    )


def query_14(start: date, end: date):
    """14. Количество бронирований по месяцам даты заезда, SQLite."""
    _period(start, end)
    month = func.strftime("%Y-%m", Booking.date_start_bookig)
    return (
        select(
            month.label("month"),
            func.count(Booking.ID_booking).label("count"),
        )
        .where(
            Booking.date_start_bookig >= start,
            Booking.date_start_bookig < end,
        )
        .group_by(month)
        .order_by(month)
    )


def query_15(start: datetime, end: datetime):
    """15. Количество услуг по дням.

    Невозможно выполнить: дата оказания услуги не хранится.
    """
    _period(start, end)
    raise NotImplementedError("В модели нет журнала и даты оказания услуг")


def query_16(start: datetime, end: datetime):
    """16. Число заселений и выселений по дням."""
    _period(start, end)
    events = union_all(
        select(
            func.date(Settlement.date_start_settlement).label("day"),
            literal(1).label("arrivals"),
            literal(0).label("departures"),
        ).where(
            Settlement.date_start_settlement >= start,
            Settlement.date_start_settlement < end,
        ),
        select(
            func.date(Settlement.date_finish_settlement).label("day"),
            literal(0).label("arrivals"),
            literal(1).label("departures"),
        ).where(
            Settlement.date_finish_settlement >= start,
            Settlement.date_finish_settlement < end,
        ),
    ).subquery()
    return (
        select(
            events.c.day,
            func.sum(events.c.arrivals).label("arrivals"),
            func.sum(events.c.departures).label("departures"),
        )
        .group_by(events.c.day)
        .order_by(events.c.day)
    )


def query_17(guest_id: int):
    """17. Длительность каждого проживания выбранного гостя в сутках."""
    days = (
        func.julianday(Settlement.date_finish_settlement)
        - func.julianday(Settlement.date_start_settlement)
    ).label("days")
    return (
        select(Settlement, days)
        .join(Booking, Settlement.fk_booking == Booking.ID_booking)
        .where(Booking.fk_guest == guest_id)
    )


def query_18(settlement_id: int):
    """18. Стоимость каждой услуги.

    Невозможно выполнить: отсутствуют количество и зафиксированная цена
    оказанной услуги.
    """
    raise NotImplementedError(
        "В модели нет количества, цены и журнала оказанных услуг"
    )


def query_19(start: datetime, end: datetime):
    """19. Стоимость услуг за период.

    Невозможно выполнить: отсутствуют дата оказания, количество и история
    стоимости услуг.
    """
    _period(start, end)
    raise NotImplementedError(
        "В модели нет даты, количества и истории стоимости оказанных услуг"
    )


def query_20(start: datetime, end: datetime, paid_statuses=("Оплачен",)):
    """20. Сумма оплаченных платежей за период."""
    _period(start, end)
    return select(
        func.coalesce(func.sum(Payment.summ), 0).label("total")
    ).where(
        Payment.date_pay >= start,
        Payment.date_pay < end,
        Payment.status.in_(paid_statuses),
    )


# ---------------------------------------------------------------------------
# 2. Запросы с использованием JOIN
# ---------------------------------------------------------------------------


def query_21(guest_id: int):
    """21. История проживания гостя: INNER JOIN через бронирование."""
    return (
        select(Guest, Settlement, Room, Bed)
        .join(Booking, Booking.fk_guest == Guest.ID_guest)
        .join(Settlement, Settlement.fk_booking == Booking.ID_booking)
        .join(Bed, Booking.fk_bed == Bed.ID_bed)
        .join(Room, Bed.fk_room == Room.ID_room)
        .where(Guest.ID_guest == guest_id)
        .order_by(Settlement.date_start_settlement)
    )


def query_22(guest_id: int, moment: datetime):
    """22. Текущая комната и койко-место гостя: INNER JOIN."""
    return query_21(guest_id).where(_current(moment))


def query_23(booking_id: int):
    """23. Данные бронирования, включая текущую ссылку на тариф."""
    return (
        select(Booking, Guest, Bed, Room, Tarif)
        .join(Guest, Booking.fk_guest == Guest.ID_guest)
        .join(Bed, Booking.fk_bed == Bed.ID_bed)
        .join(Room, Bed.fk_room == Room.ID_room)
        .join(Tarif, Room.tarif == Tarif.ID_tarif)
        .where(Booking.ID_booking == booking_id)
    )


def query_24(on_date: date, active_statuses):
    """24. Организации с действующими договорами: INNER JOIN."""
    return (
        select(Contragent, Contract)
        .join(Contract, Contragent.fk_contact == Contract.ID_contract)
        .where(
            Contract.date_start <= on_date,
            or_(
                Contract.date_finish.is_(None),
                Contract.date_finish >= on_date,
            ),
            Contract.status.in_(active_statuses),
        )
    )


def query_25(contragent_id: int):
    """25. Представитель организации и его контакты: INNER JOIN."""
    return (
        select(Contragent, Agent)
        .join(Agent, Contragent.fk_agent == Agent.ID_agent)
        .where(Contragent.ID_contragent == contragent_id)
    )


def query_26(contragent_id: int):
    """26. Гости, проживающие за счёт организации.

    В модели нет прямой связи организации с Settlement. Связь через платежи
    не доказывает, что организация оплачивает всё проживание, поэтому запрос
    не выдаёт недостоверные данные.
    """
    raise NotImplementedError(
        "Организация не привязана к проживанию как его плательщик"
    )


def query_27(guest_id: int):
    """27. Платежи, внесённые выбранным гостем через Payee: INNER JOIN."""
    return (
        select(Payment, Settlement, Guest)
        .join(Payee, Payment.fk_payee == Payee.ID_payee)
        .join(Guest, Payee.fk_guest == Guest.ID_guest)
        .join(Settlement, Payment.fk_stay == Settlement.ID_settlement)
        .where(
            Guest.ID_guest == guest_id,
            Payee.is_contragent == 0,
        )
    )


def query_28(moment: datetime):
    """28. Все гости и их текущее проживание: LEFT JOIN."""
    stays = (
        select(
            Booking.fk_guest.label("guest_id"),
            Settlement.ID_settlement.label("settlement_id"),
            Settlement.date_start_settlement,
            Settlement.date_finish_settlement,
        )
        .join(Settlement, Settlement.fk_booking == Booking.ID_booking)
        .where(_current(moment))
        .subquery()
    )
    return select(Guest, stays).outerjoin(
        stays,
        stays.c.guest_id == Guest.ID_guest,
    )


def query_29(moment: datetime):
    """29. Все койко-места и текущие проживания: эквивалент RIGHT JOIN.

    SQLAlchemy переносимо реализует RIGHT JOIN перестановкой таблиц и
    использованием LEFT JOIN от Bed. Свободные места сохраняются в результате.
    """
    occupied = (
        select(
            Booking.fk_bed.label("bed_id"),
            Guest.ID_guest.label("guest_id"),
            Guest.FIO,
            Settlement.ID_settlement.label("settlement_id"),
            Settlement.date_start_settlement,
            Settlement.date_finish_settlement,
        )
        .join(Settlement, Settlement.fk_booking == Booking.ID_booking)
        .join(Guest, Booking.fk_guest == Guest.ID_guest)
        .where(_current(moment))
        .subquery()
    )
    return select(Bed, occupied).outerjoin(
        occupied,
        occupied.c.bed_id == Bed.ID_bed,
    )


def query_30():
    """30. Все организации и договоры: FULL OUTER JOIN."""
    return select(Contragent, Contract).join(
        Contract,
        Contragent.fk_contact == Contract.ID_contract,
        full=True,
    )


def query_31():
    """31. CROSS JOIN тарифов и типов койко-мест.

    В фактической модели нет таблицы или поля типа койко-места. Bed — это
    конкретное койко-место, а не его тип, поэтому подмена смысла запроса
    запрещена.
    """
    raise NotImplementedError(
        "В модели нет таблицы или поля типа койко-места для CROSS JOIN"
    )


# ---------------------------------------------------------------------------
# 3. Запросы с вложенными запросами
# ---------------------------------------------------------------------------


def query_32(start: date, end: date):
    """32. Свободные места и комнаты через NOT EXISTS."""
    _period(start, end)
    start_dt = datetime.combine(start, time.min)
    end_dt = datetime.combine(end, time.min)

    booking_overlap = exists(
        select(1)
        .select_from(Booking)
        .where(
            Booking.fk_bed == Bed.ID_bed,
            Booking.date_start_bookig < end,
            Booking.date_finish_booking > start,
        )
    )
    stay_overlap = exists(
        select(1)
        .select_from(Settlement)
        .join(Booking, Settlement.fk_booking == Booking.ID_booking)
        .where(
            Booking.fk_bed == Bed.ID_bed,
            Settlement.date_start_settlement < end_dt,
            or_(
                Settlement.date_finish_settlement.is_(None),
                Settlement.date_finish_settlement > start_dt,
            ),
        )
    )
    return (
        select(Bed, Room)
        .join(Room, Bed.fk_room == Room.ID_room)
        .where(~booking_overlap, ~stay_overlap)
    )


def query_33():
    """33. Бронирования с пересечением на одном койко-месте."""
    other = aliased(Booking)
    conflict = exists(
        select(1)
        .select_from(other)
        .where(
            other.ID_booking != Booking.ID_booking,
            other.fk_bed == Booking.fk_bed,
            other.date_start_bookig < Booking.date_finish_booking,
            other.date_finish_booking > Booking.date_start_bookig,
        )
    )
    return select(Booking).where(conflict)


def query_34(unpaid_statuses=("не оплачено", "ожидается")):
    """34. Организации с известной суммой неоплаченных платежей."""
    total = (
        select(func.coalesce(func.sum(Payment.summ), 0))
        .select_from(Payment)
        .join(Payee, Payment.fk_payee == Payee.ID_payee)
        .where(
            Payee.fk_contragent == Contragent.ID_contragent,
            Payee.is_contragent == 1,
            Payment.status.in_(unpaid_statuses),
        )
        .correlate(Contragent)
        .scalar_subquery()
    )
    return select(Contragent, total.label("unpaid_total")).where(total > 0)


def query_35(start: date, end: date):
    """35. Средняя загрузка хостела.

    Невозможно достоверно вычислить: в модели нет истории доступности
    койко-мест, признаков ремонта и других данных для расчёта знаменателя.
    """
    _period(start, end)
    raise NotImplementedError(
        "Нет истории доступности койко-мест для расчёта загрузки"
    )


def query_36():
    """36. Доля корпоративных проживаний.

    В модели нет прямой связи Settlement с организацией. Наличие платежа
    контрагента не доказывает корпоративную принадлежность всего проживания.
    """
    raise NotImplementedError(
        "Корпоративная принадлежность проживания не хранится"
    )


def query_37(guest_id: int):
    """37. Итоговая стоимость проживания с тарифом и услугами.

    Невозможно достоверно вычислить: нет зафиксированного тарифа проживания,
    количества услуг и истории цен оказанных услуг.
    """
    raise NotImplementedError(
        "Нет истории тарифа и начислений за дополнительные услуги"
    )


def query_38(start: date, end: date):
    """38. Ближайшие бронирования через вложенный запрос границ периода."""
    _period(start, end)
    bounds = select(
        literal(start).label("start"),
        literal(end).label("end"),
    ).subquery()
    return select(Booking).where(
        Booking.date_start_bookig >= select(bounds.c.start).scalar_subquery(),
        Booking.date_start_bookig < select(bounds.c.end).scalar_subquery(),
    )


# Справочник функций для удобного вызова из интерфейса приложения.
QUERY_FUNCTIONS = {
    number: globals()[f"query_{number}"] for number in range(1, 39)
}


if __name__ == "__main__":
    print(
        "Модуль содержит функции query_1--query_38. "
        "Создайте Session и передайте её в execute_query()."
    )
