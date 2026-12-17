from typing import Optional
import datetime
import decimal

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.schema import CreateIndex

from backend.db_engine import Base, engine

class Adress(Base):
    __tablename__ = 'Adress'

    ID_address: Mapped[int] = mapped_column(Integer, primary_key=True)
    post_index: Mapped[str] = mapped_column(Text, nullable=False)
    subject: Mapped[str] = mapped_column(String(40), nullable=False)
    city: Mapped[str] = mapped_column(String(20), nullable=False)
    street: Mapped[Optional[str]] = mapped_column(Text)
    house: Mapped[Optional[str]] = mapped_column(Text)

    Contragent_fk_address: Mapped[list['Contragent']] = (
        relationship('Contragent', foreign_keys='[Contragent.fk_address]', back_populates='Adress_'))
    Contragent_fk_correspondenceAddress: Mapped[list['Contragent']] =\
        relationship('Contragent', foreign_keys='[Contragent.fk_correspondenceAddress]', back_populates='Adress1')


class Agent(Base):
    __tablename__ = 'Agent'

    ID_agent: Mapped[int] = mapped_column(Integer, primary_key=True)
    FIO: Mapped[str] = mapped_column(String(40), nullable=False)
    contact_title: Mapped[str] = mapped_column(Text, nullable=False)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(15))

    Contragent: Mapped['Contragent'] = relationship('Contragent', uselist=False, back_populates='Agent_')


class Contract(Base):
    __tablename__ = 'Contract'

    ID_contract: Mapped[int] = mapped_column(Integer, primary_key=True)
    contact_name: Mapped[str] = mapped_column(Text, nullable=False)
    date_start: Mapped[datetime.date] = mapped_column(Date, nullable=False, server_default=text('CURRENT_DATE'))
    date_finish: Mapped[Optional[datetime.date]] = mapped_column(Date)
    status: Mapped[Optional[str]] = mapped_column(String(10))

    Contragent: Mapped['Contragent'] = relationship('Contragent', uselist=False, back_populates='Contract_')


class Guest(Base):
    __tablename__ = 'Guest'

    ID_guest: Mapped[int] = mapped_column(Integer, primary_key=True)
    FIO: Mapped[str] = mapped_column(String(40), nullable=False)
    date_born: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    seria_pasport: Mapped[str] = mapped_column(String(4), nullable=False)
    number_pasport: Mapped[str] = mapped_column(String(6), nullable=False)
    who_gave: Mapped[str] = mapped_column(String(30), nullable=False)
    date_issue: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    registration: Mapped[str] = mapped_column(String(100), nullable=False)
    citizenship: Mapped[str] = mapped_column(String(15), nullable=False)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(15))

    Payee: Mapped[list['Payee']] = relationship('Payee', back_populates='Guest_')
    Booking: Mapped[list['Booking']] = relationship('Booking', back_populates='Guest_')


class Requisites(Base):
    __tablename__ = 'Requisites'

    ID_requisites: Mapped[int] = mapped_column(Integer, primary_key=True)
    fk_contragent: Mapped[str] = mapped_column(Text, nullable=False)
    requisites_score: Mapped[str] = mapped_column(String(20), nullable=False)
    BIK: Mapped[str] = mapped_column(String(9), nullable=False)
    correspondent_scope: Mapped[str] = mapped_column(String(20), nullable=False)
    name_bank: Mapped[Optional[str]] = mapped_column(String(200))

    Contragent: Mapped[list['Contragent']] = relationship('Contragent', back_populates='Requisites_')


class Service(Base):
    __tablename__ = 'Service'

    ID_service: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(30), nullable=False)
    type_services: Mapped[Optional[str]] = mapped_column(String(30))
    discription: Mapped[Optional[str]] = mapped_column(String(100))
    cost: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric)

    Settlement: Mapped[list['Settlement']] = relationship('Settlement', back_populates='Service_')


class Tarif(Base):
    __tablename__ = 'Tarif'

    ID_tarif: Mapped[int] = mapped_column(Integer, primary_key=True)
    date_start_tarif: Mapped[datetime.date] = mapped_column(Date, nullable=False, server_default=text('CURRENT_DATE'))
    cost: Mapped[Optional[int]] = mapped_column(Integer)
    date_finisg_tarif: Mapped[Optional[datetime.date]] = mapped_column(Date)
    conditions: Mapped[Optional[str]] = mapped_column(String(100))

    Room: Mapped['Room'] = relationship('Room', uselist=False, back_populates='Tarif_')


class Contragent(Base):
    __tablename__ = 'Contragent'
    __table_args__ = (
        UniqueConstraint('fk_agent', name='unq_Контрагент_fk_agent'),
        UniqueConstraint('fk_contact', name='unq_Контрагент_fk_contact'),
        Index('unq_fk_agent', 'fk_agent', unique=True),
        Index('unq_fk_contact', 'fk_contact', unique=True)
    )

    ID_contragent: Mapped[int] = mapped_column(Integer, primary_key=True)
    code_company: Mapped[str] = mapped_column(Text, nullable=False)
    company_name: Mapped[str] = mapped_column(Text, nullable=False)
    OGRN: Mapped[str] = mapped_column(Text, nullable=False)
    INN: Mapped[str] = mapped_column(Text, nullable=False)
    KPP: Mapped[str] = mapped_column(Text, nullable=False)
    fk_agent: Mapped[int] = mapped_column(ForeignKey('Agent.ID_agent'), nullable=False)
    fk_contact: Mapped[int] = mapped_column(ForeignKey('Contract.ID_contract'), nullable=False)
    fk_address: Mapped[int] = mapped_column(ForeignKey('Adress.ID_address'), nullable=False)
    fk_correspondenceAddress: Mapped[int] = mapped_column(ForeignKey('Adress.ID_address'), nullable=False)
    fk_requisites: Mapped[int] = mapped_column(ForeignKey('Requisites.ID_requisites'), nullable=False)
    short_company_name: Mapped[Optional[str]] = mapped_column(Text)
    branch: Mapped[Optional[str]] = mapped_column(Text)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(15))
    contact_email: Mapped[Optional[str]] = mapped_column(Text)

    Adress_: Mapped['Adress'] = relationship('Adress', foreign_keys=[fk_address], back_populates='Contragent_fk_address')
    Agent_: Mapped['Agent'] = relationship('Agent', back_populates='Contragent')
    Contract_: Mapped['Contract'] = relationship('Contract', back_populates='Contragent')
    Adress1: Mapped['Adress'] = relationship('Adress', foreign_keys=[fk_correspondenceAddress], back_populates='Contragent_fk_correspondenceAddress')
    Requisites_: Mapped['Requisites'] = relationship('Requisites', back_populates='Contragent')
    Payee: Mapped[list['Payee']] = relationship('Payee', back_populates='Contragent_')


class Room(Base):
    __tablename__ = 'Room'
    __table_args__ = (
        UniqueConstraint('tarif', name='unq_Комната_rate'),
        Index('unq_rate', 'tarif', unique=True)
    )

    ID_room: Mapped[int] = mapped_column(Integer, primary_key=True)
    number_room: Mapped[int] = mapped_column(Integer, nullable=False)
    count_bed: Mapped[int] = mapped_column(Integer, nullable=False)
    tarif: Mapped[decimal.Decimal] = mapped_column(ForeignKey('Tarif.ID_tarif'), nullable=False)

    Tarif_: Mapped['Tarif'] = relationship('Tarif', back_populates='Room')
    Bed: Mapped[list['Bed']] = relationship('Bed', back_populates='Room_')
    Images: Mapped[list['RoomImage']] = relationship('RoomImage', back_populates='Room_', cascade='all, delete-orphan')


class Bed(Base):
    __tablename__ = 'Bed'
    __table_args__ = (
        UniqueConstraint('fk_room', 'number_bed', name='unq_Койка-место_number_room'),
        Index('unq_number_room', 'fk_room', 'number_bed', unique=True)
    )

    ID_bed: Mapped[int] = mapped_column(Integer, primary_key=True)
    fk_room: Mapped[int] = mapped_column(ForeignKey('Room.ID_room', onupdate='CASCADE'), nullable=False)
    number_bed: Mapped[int] = mapped_column(Integer, nullable=False)
    bed_type: Mapped[Optional[str]] = mapped_column(Text)

    Room_: Mapped['Room'] = relationship('Room', back_populates='Bed')
    Booking: Mapped[list['Booking']] = relationship('Booking', back_populates='Bed_')


class Payee(Base):
    __tablename__ = 'Payee'

    ID_payee: Mapped[int] = mapped_column(Integer, primary_key=True)
    fk_guest: Mapped[str] = mapped_column(ForeignKey('Guest.ID_guest'), nullable=False)
    is_contragent: Mapped[decimal.Decimal] = mapped_column(Numeric, nullable=False)
    fk_contragent: Mapped[str] = mapped_column(ForeignKey('Contragent.ID_contragent'), nullable=False)

    Contragent_: Mapped['Contragent'] = relationship('Contragent', back_populates='Payee')
    Guest_: Mapped['Guest'] = relationship('Guest', back_populates='Payee')
    Payment: Mapped[list['Payment']] = relationship('Payment', back_populates='Payee_')


class Booking(Base):
    __tablename__ = 'Booking'

    ID_booking: Mapped[int] = mapped_column(Integer, primary_key=True)
    fk_guest: Mapped[int] = mapped_column(ForeignKey('Guest.ID_guest', ondelete='CASCADE', onupdate='CASCADE'), nullable=False)
    fk_bed: Mapped[int] = mapped_column(ForeignKey('Bed.ID_bed'), nullable=False)
    date_start_bookig: Mapped[datetime.date] = mapped_column(Date, nullable=False, server_default=text('CURRENT_DATE'))
    date_finish_booking: Mapped[datetime.date] = mapped_column(Date, nullable=False, server_default=text('CURRENT_DATE'))
    status: Mapped[Optional[str]] = mapped_column(String(15))
    comment: Mapped[Optional[str]] = mapped_column(Text)

    Bed_: Mapped['Bed'] = relationship('Bed', back_populates='Booking')
    Guest_: Mapped['Guest'] = relationship('Guest', back_populates='Booking')
    Settlement: Mapped['Settlement'] = relationship('Settlement', uselist=False, back_populates='Booking_')


class Settlement(Base):
    __tablename__ = 'Settlement'
    __table_args__ = (
        UniqueConstraint('fk_booking', name='unq_Проживание_fk_guest'),
        Index('unq_fk_guest', 'fk_booking', unique=True)
    )

    ID_settlement: Mapped[int] = mapped_column(Integer, primary_key=True)
    fk_booking: Mapped[int] = mapped_column(ForeignKey('Booking.ID_booking', ondelete='CASCADE'), nullable=False)
    date_start_settlement: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    fk_services: Mapped[decimal.Decimal] = mapped_column(ForeignKey('Service.ID_service'), nullable=False)
    date_finish_settlement: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    count_night: Mapped[Optional[int]] = mapped_column(Integer)

    Booking_: Mapped['Booking'] = relationship('Booking', back_populates='Settlement')
    Service_: Mapped['Service'] = relationship('Service', back_populates='Settlement')
    Payment: Mapped[list['Payment']] = relationship('Payment', back_populates='Settlement_')


class RoomCatalog(Base):
    __tablename__ = 'RoomCatalog'

    ID_catalog: Mapped[int] = mapped_column(Integer, primary_key=True)
    fk_room: Mapped[int] = mapped_column(ForeignKey('Room.ID_room', ondelete='CASCADE'), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(Text, default='Комната')
    category: Mapped[str] = mapped_column(Text, default='Размещение')
    description: Mapped[Optional[str]] = mapped_column(Text)
    image_url: Mapped[Optional[str]] = mapped_column(Text)
    is_published: Mapped[bool] = mapped_column(default=True)


class RoomImage(Base):
    __tablename__ = 'RoomImage'

    ID_image: Mapped[int] = mapped_column(Integer, primary_key=True)
    fk_room: Mapped[int] = mapped_column(ForeignKey('Room.ID_room', ondelete='CASCADE'), nullable=False)
    image_url: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    Room_: Mapped['Room'] = relationship('Room', back_populates='Images')


class GuestExtra(Base):
    __tablename__ = 'GuestExtra'

    ID_extra: Mapped[int] = mapped_column(Integer, primary_key=True)
    fk_guest: Mapped[int] = mapped_column(ForeignKey('Guest.ID_guest', ondelete='CASCADE'), unique=True, nullable=False)
    comment: Mapped[Optional[str]] = mapped_column(Text)


class PaymentService(Base):
    __tablename__ = 'PaymentService'

    fk_payment: Mapped[int] = mapped_column(ForeignKey('Payment.ID_payment', ondelete='CASCADE'), primary_key=True)
    fk_service: Mapped[int] = mapped_column(ForeignKey('Service.ID_service'), primary_key=True, index=True)


class Payment(Base):
    __tablename__ = 'Payment'

    ID_payment: Mapped[int] = mapped_column(Integer, primary_key=True)
    fk_stay: Mapped[int] = mapped_column(ForeignKey('Settlement.ID_settlement'), nullable=False)
    date_pay: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    summ: Mapped[decimal.Decimal] = mapped_column(Numeric, nullable=False)
    type_pay: Mapped[str] = mapped_column(String(15), nullable=False)
    fk_payee: Mapped[int] = mapped_column(ForeignKey('Payee.ID_payee'), nullable=False)
    status: Mapped[Optional[str]] = mapped_column(Text)

    Payee_: Mapped['Payee'] = relationship('Payee', back_populates='Payment')
    Settlement_: Mapped['Settlement'] = relationship('Settlement', back_populates='Payment')


class FinanceTax(Base):
    __tablename__ = 'FinanceTax'

    month: Mapped[datetime.date] = mapped_column(Date, primary_key=True)
    amount_kopecks: Mapped[int] = mapped_column(Integer, nullable=False)


CRM_QUERY_INDEXES = (
    Index('idx_booking_bed_dates', Booking.fk_bed, Booking.date_start_bookig, Booking.date_finish_booking),
    Index('idx_booking_guest', Booking.fk_guest),
    Index('idx_booking_finish', Booking.date_finish_booking),
    Index('idx_payment_date_pay', Payment.date_pay),
    Index('idx_payment_stay', Payment.fk_stay),
    Index('idx_payment_payee', Payment.fk_payee),
    Index('idx_room_image_room_position', RoomImage.fk_room, RoomImage.position, RoomImage.ID_image),
)

Base.metadata.create_all(engine)

# create_all не обновляет колонки и индексы уже существующих таблиц.
with engine.begin() as connection:
    inspector = inspect(connection)
    columns = {col["name"] for col in inspector.get_columns("Booking")}
    if "comment" not in columns:
        connection.exec_driver_sql('ALTER TABLE "Booking" ADD COLUMN comment TEXT')
    bed_columns = {col["name"] for col in inspector.get_columns("Bed")}
    if "bed_type" not in bed_columns:
        connection.exec_driver_sql('ALTER TABLE "Bed" ADD COLUMN bed_type TEXT')
    for index in CRM_QUERY_INDEXES:
        connection.execute(CreateIndex(index, if_not_exists=True))
