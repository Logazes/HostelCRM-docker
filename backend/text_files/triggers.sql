-- Триггеры бизнес-целостности для схемы laba1.sql.
-- Каждый запрет задан отдельно для INSERT и UPDATE: всего 20 триггеров.
-- NULL намеренно не подменяется бизнес-проверками: обязательность NULL
-- обеспечивается NOT NULL схемы, а необязательные поля проверяются только
-- когда в них передано значение.
-- Важно: существующие строки этими триггерами не проверяются.
-- PRAGMA foreign_keys = ON нужно выполнять отдельно на каждом соединении.
-- Статусы бронирований/платежей и суммы платежей здесь намеренно не ограничены.

-- 1. Бронирование: дата начала должна быть раньше даты окончания.
CREATE TRIGGER booking_dates_insert
BEFORE INSERT ON Booking
WHEN julianday(NEW.date_start_bookig) IS NULL
  OR julianday(NEW.date_finish_booking) IS NULL
  OR julianday(NEW.date_start_bookig) >= julianday(NEW.date_finish_booking)
BEGIN
  SELECT RAISE(ABORT, 'Booking: дата начала должна быть раньше даты окончания');
END;

CREATE TRIGGER booking_dates_update
BEFORE UPDATE ON Booking
WHEN julianday(NEW.date_start_bookig) IS NULL
  OR julianday(NEW.date_finish_booking) IS NULL
  OR julianday(NEW.date_start_bookig) >= julianday(NEW.date_finish_booking)
BEGIN
  SELECT RAISE(ABORT, 'Booking: дата начала должна быть раньше даты окончания');
END;

-- 2. Бронирование: на одном месте не допускаются пересекающиеся
-- полуоткрытые интервалы [начало, конец), независимо от status.
CREATE TRIGGER booking_overlap_insert
BEFORE INSERT ON Booking
WHEN EXISTS (
  SELECT 1 FROM Booking AS b
  WHERE b.fk_bed = NEW.fk_bed
    AND julianday(b.date_start_bookig) < julianday(NEW.date_finish_booking)
    AND julianday(b.date_finish_booking) > julianday(NEW.date_start_bookig)
)
BEGIN
  SELECT RAISE(ABORT, 'Booking: пересечение бронирований на месте');
END;

CREATE TRIGGER booking_overlap_update
BEFORE UPDATE ON Booking
WHEN EXISTS (
  SELECT 1 FROM Booking AS b
  WHERE b.ID_booking <> OLD.ID_booking
    AND b.fk_bed = NEW.fk_bed
    AND julianday(b.date_start_bookig) < julianday(NEW.date_finish_booking)
    AND julianday(b.date_finish_booking) > julianday(NEW.date_start_bookig)
)
BEGIN
  SELECT RAISE(ABORT, 'Booking: пересечение бронирований на месте');
END;

-- 3. Проживание: корректный интервал; NULL даты окончания допустима схемой.
CREATE TRIGGER settlement_dates_insert
BEFORE INSERT ON Settlement
WHEN julianday(NEW.date_start_settlement) IS NULL
  OR (NEW.date_finish_settlement IS NOT NULL
      AND (julianday(NEW.date_finish_settlement) IS NULL
           OR julianday(NEW.date_start_settlement) >= julianday(NEW.date_finish_settlement)))
BEGIN
  SELECT RAISE(ABORT, 'Settlement: некорректные даты проживания');
END;

CREATE TRIGGER settlement_dates_update
BEFORE UPDATE ON Settlement
WHEN julianday(NEW.date_start_settlement) IS NULL
  OR (NEW.date_finish_settlement IS NOT NULL
      AND (julianday(NEW.date_finish_settlement) IS NULL
           OR julianday(NEW.date_start_settlement) >= julianday(NEW.date_finish_settlement)))
BEGIN
  SELECT RAISE(ABORT, 'Settlement: некорректные даты проживания');
END;

-- 4. Количество ночей не может быть отрицательным; NULL оставляется схеме.
CREATE TRIGGER settlement_nights_insert
BEFORE INSERT ON Settlement
WHEN NEW.count_night < 0
BEGIN
  SELECT RAISE(ABORT, 'Settlement: количество ночей не может быть отрицательным');
END;

CREATE TRIGGER settlement_nights_update
BEFORE UPDATE ON Settlement
WHEN NEW.count_night < 0
BEGIN
  SELECT RAISE(ABORT, 'Settlement: количество ночей не может быть отрицательным');
END;

-- 5. Флаг плательщика допускает только 0 или 1; NULL отклоняется NOT NULL.
CREATE TRIGGER payee_flag_insert
BEFORE INSERT ON Payee
WHEN NEW.is_contragent NOT IN (0, 1)
BEGIN
  SELECT RAISE(ABORT, 'Payee: is_contragent должен быть 0 или 1');
END;

CREATE TRIGGER payee_flag_update
BEFORE UPDATE ON Payee
WHEN NEW.is_contragent NOT IN (0, 1)
BEGIN
  SELECT RAISE(ABORT, 'Payee: is_contragent должен быть 0 или 1');
END;

-- 6. Цена услуги, если указана, неотрицательна.
CREATE TRIGGER service_cost_insert
BEFORE INSERT ON Service
WHEN NEW.cost < 0
BEGIN
  SELECT RAISE(ABORT, 'Service: цена не может быть отрицательной');
END;

CREATE TRIGGER service_cost_update
BEFORE UPDATE ON Service
WHEN NEW.cost < 0
BEGIN
  SELECT RAISE(ABORT, 'Service: цена не может быть отрицательной');
END;

-- 7. Цена тарифа, если указана, неотрицательна.
CREATE TRIGGER tarif_cost_insert
BEFORE INSERT ON Tarif
WHEN NEW.cost < 0
BEGIN
  SELECT RAISE(ABORT, 'Tarif: цена не может быть отрицательной');
END;

CREATE TRIGGER tarif_cost_update
BEFORE UPDATE ON Tarif
WHEN NEW.cost < 0
BEGIN
  SELECT RAISE(ABORT, 'Tarif: цена не может быть отрицательной');
END;

-- 8. В комнате должно быть положительное количество мест.
CREATE TRIGGER room_beds_insert
BEFORE INSERT ON Room
WHEN NEW.count_bed <= 0
BEGIN
  SELECT RAISE(ABORT, 'Room: количество мест должно быть положительным');
END;

CREATE TRIGGER room_beds_update
BEFORE UPDATE ON Room
WHEN NEW.count_bed <= 0
BEGIN
  SELECT RAISE(ABORT, 'Room: количество мест должно быть положительным');
END;

-- 9. Номер комнаты уникален. Ограничение действует также на UPDATE.
CREATE TRIGGER room_number_insert
BEFORE INSERT ON Room
WHEN EXISTS (SELECT 1 FROM Room AS r WHERE r.number_room = NEW.number_room)
BEGIN
  SELECT RAISE(ABORT, 'Room: номер комнаты уже используется');
END;

CREATE TRIGGER room_number_update
BEFORE UPDATE ON Room
WHEN EXISTS (
  SELECT 1 FROM Room AS r
  WHERE r.ID_room <> OLD.ID_room AND r.number_room = NEW.number_room
)
BEGIN
  SELECT RAISE(ABORT, 'Room: номер комнаты уже используется');
END;

-- 10. Серия и номер паспорта гостя уникальны как составная пара.
CREATE TRIGGER guest_passport_insert
BEFORE INSERT ON Guest
WHEN EXISTS (
  SELECT 1 FROM Guest AS g
  WHERE g.seria_pasport = NEW.seria_pasport
    AND g.number_pasport = NEW.number_pasport
)
BEGIN
  SELECT RAISE(ABORT, 'Guest: серия и номер паспорта уже используются');
END;

CREATE TRIGGER guest_passport_update
BEFORE UPDATE ON Guest
WHEN EXISTS (
  SELECT 1 FROM Guest AS g
  WHERE g.ID_guest <> OLD.ID_guest
    AND g.seria_pasport = NEW.seria_pasport
    AND g.number_pasport = NEW.number_pasport
)
BEGIN
  SELECT RAISE(ABORT, 'Guest: серия и номер паспорта уже используются');
END;
