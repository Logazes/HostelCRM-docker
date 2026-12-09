-- ============================================================================
-- SQL-запросы к базе данных хостела
-- ============================================================================
-- Файл подготовлен на основе hostel_queries_sqlalchemy.py и фактических
-- имён полей, используемых в model.py.
-- СУБД: SQLite 3.39+.
--
-- В запросах используются именованные параметры вида :parameter.
-- Перед выполнением их нужно заменить значениями в используемом клиенте БД
-- или передать через SQLAlchemy text().
--
-- Предполагаемые имена таблиц совпадают с именами ORM-моделей:
-- Guest, Room, Bed, Booking, Settlement, Payment, Payee, Contragent,
-- Contract, Agent, Tarif.
-- Если в model.py заданы другие значения __tablename__, имена таблиц
-- в этом файле необходимо заменить.
--
-- Полуоткрытый интервал [начало, конец) используется во всех периодах:
-- начало включается, конец не включается.
--
-- Ограничения текущей модели:
-- 1) нет журнала оказанных услуг, количества и даты оказания;
-- 2) нет прямой связи Settlement с организацией-плательщиком;
-- 3) нет таблицы типов койко-мест;
-- 4) нет истории доступности койко-мест;
-- 5) нет зафиксированного тарифа и начислений на конкретное проживание.
-- Поэтому невозможные запросы отмечены в конце файла и не имитируются
-- недостоверными SQL-конструкциями.


-- ============================================================================
-- 1. ПРОСТЫЕ ЗАПРОСЫ И ЗАПРОСЫ ПО ОДНОЙ ТАБЛИЦЕ
-- ============================================================================

-- query_1. Гости, у которых фактическое начало проживания приходится
-- на выбранный день.
-- Параметры: :day_start и :day_end — 'YYYY-MM-DD HH:MM:SS'.
SELECT g.*, s.*
FROM "Guest" AS g
JOIN "Booking" AS b ON b.fk_guest = g.ID_guest
JOIN "Settlement" AS s ON s.fk_booking = b.ID_booking
WHERE s.date_start_settlement >= :day_start
  AND s.date_start_settlement < :day_end;


-- query_2. Гости, у которых фактическое окончание проживания приходится
-- на выбранный день.
SELECT g.*, s.*
FROM "Guest" AS g
JOIN "Booking" AS b ON b.fk_guest = g.ID_guest
JOIN "Settlement" AS s ON s.fk_booking = b.ID_booking
WHERE s.date_finish_settlement >= :day_start
  AND s.date_finish_settlement < :day_end;


-- query_3. Поиск гостя по ФИО, телефону, серии или номеру паспорта.
-- Параметр: :value.
--
-- Перед выполнением значения % и _ в параметре :value нужно экранировать
-- обратным слешем. Например, значение '100%' передаётся как '100\\%'.
-- Параметр :value_without_spaces должен содержать то же значение без пробелов.
SELECT g.*
FROM "Guest" AS g
WHERE g.FIO LIKE '%' || :value || '%' ESCAPE '\\'
   OR g.contact_phone LIKE '%' || :value || '%' ESCAPE '\\'
   OR g.seria_pasport LIKE '%' || :value || '%' ESCAPE '\\'
   OR g.number_pasport LIKE '%' || :value || '%' ESCAPE '\\'
   OR COALESCE(g.seria_pasport, '') || COALESCE(g.number_pasport, '')
      LIKE '%' || :value_without_spaces || '%' ESCAPE '\\';


-- query_4. Бронирования, действующие на указанную дату.
-- Параметр: :selected_date — 'YYYY-MM-DD'.
SELECT b.*
FROM "Booking" AS b
WHERE b.date_start_bookig <= :selected_date
  AND b.date_finish_booking > :selected_date;


-- query_5. Бронирования, начинающиеся в заданном интервале.
-- Параметры: :period_start, :period_end.
SELECT b.*
FROM "Booking" AS b
WHERE b.date_start_bookig >= :period_start
  AND b.date_start_bookig < :period_end;


-- query_6. Гости, фактически проживающие на указанный момент.
-- Параметр: :moment — дата и время.
SELECT g.*, s.*
FROM "Guest" AS g
JOIN "Booking" AS b ON b.fk_guest = g.ID_guest
JOIN "Settlement" AS s ON s.fk_booking = b.ID_booking
WHERE s.date_start_settlement <= :moment
  AND (s.date_finish_settlement IS NULL
       OR s.date_finish_settlement > :moment);


-- query_7. Проживания, заканчивающиеся в выбранный период.
-- Параметры: :period_start, :period_end.
SELECT s.*
FROM "Settlement" AS s
WHERE s.date_finish_settlement >= :period_start
  AND s.date_finish_settlement < :period_end;


-- query_9. Неоплаченные и ожидающие платежи.
-- Для других статусов замените список в IN(...).
SELECT p.*
FROM "Payment" AS p
WHERE p.status IN (:status_unpaid, :status_pending);


-- query_10. Организации с договорами, истёкшими до указанной даты.
-- Параметр: :on_date.
SELECT c.*, ct.*
FROM "Contragent" AS c
JOIN "Contract" AS ct ON c.fk_contact = ct.ID_contract
WHERE ct.date_finish < :on_date;


-- query_11. Ближайшие бронирования с сортировкой по дате заезда.
-- Параметры: :period_start, :period_end.
SELECT b.*
FROM "Booking" AS b
WHERE b.date_start_bookig >= :period_start
  AND b.date_start_bookig < :period_end
ORDER BY b.date_start_bookig ASC, b.ID_booking ASC;


-- query_12. Выезды в выбранном периоде с сортировкой по дате и ФИО.
-- Параметры: :period_start, :period_end.
SELECT g.*, s.*
FROM "Guest" AS g
JOIN "Booking" AS b ON b.fk_guest = g.ID_guest
JOIN "Settlement" AS s ON s.fk_booking = b.ID_booking
WHERE s.date_finish_settlement >= :period_start
  AND s.date_finish_settlement < :period_end
ORDER BY s.date_finish_settlement ASC, g.FIO ASC, g.ID_guest ASC;


-- query_13. Платежи по проживаниям выбранного гостя.
-- Параметр: :guest_id.
SELECT p.*
FROM "Payment" AS p
JOIN "Settlement" AS s ON p.fk_stay = s.ID_settlement
JOIN "Booking" AS b ON s.fk_booking = b.ID_booking
WHERE b.fk_guest = :guest_id
ORDER BY p.date_pay ASC, p.ID_payment ASC;


-- query_14. Количество бронирований по месяцам даты заезда.
-- Параметры: :period_start, :period_end.
SELECT strftime('%Y-%m', b.date_start_bookig) AS month,
       COUNT(b.ID_booking) AS count
FROM "Booking" AS b
WHERE b.date_start_bookig >= :period_start
  AND b.date_start_bookig < :period_end
GROUP BY strftime('%Y-%m', b.date_start_bookig)
ORDER BY month ASC;


-- query_16. Число заселений и выселений по дням.
-- Параметры: :period_start, :period_end — datetime.
WITH events AS (
    SELECT date(s.date_start_settlement) AS day,
           1 AS arrivals,
           0 AS departures
    FROM "Settlement" AS s
    WHERE s.date_start_settlement >= :period_start
      AND s.date_start_settlement < :period_end
    UNION ALL
    SELECT date(s.date_finish_settlement) AS day,
           0 AS arrivals,
           1 AS departures
    FROM "Settlement" AS s
    WHERE s.date_finish_settlement >= :period_start
      AND s.date_finish_settlement < :period_end
)
SELECT day,
       SUM(arrivals) AS arrivals,
       SUM(departures) AS departures
FROM events
GROUP BY day
ORDER BY day ASC;


-- query_17. Продолжительность каждого проживания выбранного гостя в сутках.
-- Параметр: :guest_id.
SELECT s.*,
       julianday(s.date_finish_settlement)
       - julianday(s.date_start_settlement) AS days
FROM "Settlement" AS s
JOIN "Booking" AS b ON s.fk_booking = b.ID_booking
WHERE b.fk_guest = :guest_id;


-- query_20. Сумма оплаченных платежей за период.
-- Параметры: :period_start, :period_end, :paid_status.
SELECT COALESCE(SUM(p.summ), 0) AS total
FROM "Payment" AS p
WHERE p.date_pay >= :period_start
  AND p.date_pay < :period_end
  AND p.status IN (:paid_status);


-- ============================================================================
-- 2. ЗАПРОСЫ С JOIN
-- ============================================================================

-- query_21. История проживания гостя. INNER JOIN.
-- Параметр: :guest_id.
SELECT g.*, s.*, r.*, bd.*
FROM "Guest" AS g
JOIN "Booking" AS b ON b.fk_guest = g.ID_guest
JOIN "Settlement" AS s ON s.fk_booking = b.ID_booking
JOIN "Bed" AS bd ON b.fk_bed = bd.ID_bed
JOIN "Room" AS r ON bd.fk_room = r.ID_room
WHERE g.ID_guest = :guest_id
ORDER BY s.date_start_settlement ASC;


-- query_22. Текущая комната и койко-место выбранного гостя. INNER JOIN.
-- Параметры: :guest_id, :moment.
SELECT g.*, s.*, r.*, bd.*
FROM "Guest" AS g
JOIN "Booking" AS b ON b.fk_guest = g.ID_guest
JOIN "Settlement" AS s ON s.fk_booking = b.ID_booking
JOIN "Bed" AS bd ON b.fk_bed = bd.ID_bed
JOIN "Room" AS r ON bd.fk_room = r.ID_room
WHERE g.ID_guest = :guest_id
  AND s.date_start_settlement <= :moment
  AND (s.date_finish_settlement IS NULL
       OR s.date_finish_settlement > :moment);


-- query_23. Бронь, гость, место, комната и тариф. INNER JOIN.
-- Параметр: :booking_id.
SELECT b.*, g.*, bd.*, r.*, t.*
FROM "Booking" AS b
JOIN "Guest" AS g ON b.fk_guest = g.ID_guest
JOIN "Bed" AS bd ON b.fk_bed = bd.ID_bed
JOIN "Room" AS r ON bd.fk_room = r.ID_room
JOIN "Tarif" AS t ON r.tarif = t.ID_tarif
WHERE b.ID_booking = :booking_id;


-- query_24. Организации с действующими договорами. INNER JOIN.
-- Параметры: :on_date, :active_status.
SELECT c.*, ct.*
FROM "Contragent" AS c
JOIN "Contract" AS ct ON c.fk_contact = ct.ID_contract
WHERE ct.date_start <= :on_date
  AND (ct.date_finish IS NULL OR ct.date_finish >= :on_date)
  AND ct.status IN (:active_status);


-- query_25. Представитель организации и контакты. INNER JOIN.
-- Параметр: :contragent_id.
SELECT c.*, a.*
FROM "Contragent" AS c
JOIN "Agent" AS a ON c.fk_agent = a.ID_agent
WHERE c.ID_contragent = :contragent_id;


-- query_27. Платежи, внесённые выбранным гостем как физическим лицом.
-- Параметр: :guest_id.
SELECT p.*, s.*, g.*
FROM "Payment" AS p
JOIN "Payee" AS py ON p.fk_payee = py.ID_payee
JOIN "Guest" AS g ON py.fk_guest = g.ID_guest
JOIN "Settlement" AS s ON p.fk_stay = s.ID_settlement
WHERE g.ID_guest = :guest_id
  AND py.is_contragent = 0;


-- query_28. Все гости и их текущие проживания, если они имеются. LEFT JOIN.
-- Параметр: :moment.
WITH current_stays AS (
    SELECT b.fk_guest AS guest_id,
           s.ID_settlement AS settlement_id,
           s.date_start_settlement,
           s.date_finish_settlement
    FROM "Booking" AS b
    JOIN "Settlement" AS s ON s.fk_booking = b.ID_booking
    WHERE s.date_start_settlement <= :moment
      AND (s.date_finish_settlement IS NULL
           OR s.date_finish_settlement > :moment)
)
SELECT g.*, cs.*
FROM "Guest" AS g
LEFT JOIN current_stays AS cs ON cs.guest_id = g.ID_guest;


-- query_29. Все койко-места и текущие проживания, включая свободные места.
-- Эквивалент RIGHT JOIN через LEFT JOIN от таблицы Bed.
-- Параметр: :moment.
WITH occupied_beds AS (
    SELECT b.fk_bed AS bed_id,
           g.ID_guest AS guest_id,
           g.FIO,
           s.ID_settlement AS settlement_id,
           s.date_start_settlement,
           s.date_finish_settlement
    FROM "Booking" AS b
    JOIN "Settlement" AS s ON s.fk_booking = b.ID_booking
    JOIN "Guest" AS g ON b.fk_guest = g.ID_guest
    WHERE s.date_start_settlement <= :moment
      AND (s.date_finish_settlement IS NULL
           OR s.date_finish_settlement > :moment)
)
SELECT bd.*, ob.*
FROM "Bed" AS bd
LEFT JOIN occupied_beds AS ob ON ob.bed_id = bd.ID_bed;


-- query_30. Все организации и договоры. FULL OUTER JOIN.
-- Требуется SQLite 3.39+.
SELECT c.*, ct.*
FROM "Contragent" AS c
FULL OUTER JOIN "Contract" AS ct
    ON c.fk_contact = ct.ID_contract;


-- ============================================================================
-- 3. ЗАПРОСЫ С ВЛОЖЕННЫМИ ЗАПРОСАМИ
-- ============================================================================

-- query_32. Свободные койко-места и комнаты на выбранный период.
-- Параметры: :period_start, :period_end — date;
-- :period_start_datetime, :period_end_datetime — datetime.
SELECT bd.*, r.*
FROM "Bed" AS bd
JOIN "Room" AS r ON bd.fk_room = r.ID_room
WHERE NOT EXISTS (
    SELECT 1
    FROM "Booking" AS b
    WHERE b.fk_bed = bd.ID_bed
      AND b.date_start_bookig < :period_end
      AND b.date_finish_booking > :period_start
)
AND NOT EXISTS (
    SELECT 1
    FROM "Settlement" AS s
    JOIN "Booking" AS b2 ON s.fk_booking = b2.ID_booking
    WHERE b2.fk_bed = bd.ID_bed
      AND s.date_start_settlement < :period_end_datetime
      AND (s.date_finish_settlement IS NULL
           OR s.date_finish_settlement > :period_start_datetime)
);


-- query_33. Бронирования с пересечением на одном койко-месте.
SELECT b.*
FROM "Booking" AS b
WHERE EXISTS (
    SELECT 1
    FROM "Booking" AS other
    WHERE other.ID_booking <> b.ID_booking
      AND other.fk_bed = b.fk_bed
      AND other.date_start_bookig < b.date_finish_booking
      AND other.date_finish_booking > b.date_start_bookig
);


-- query_34. Организации с известной суммой неоплаченных платежей.
-- Коррелированный вложенный запрос.
-- Параметры: :status_unpaid, :status_pending.
SELECT c.*,
       (
           SELECT COALESCE(SUM(p.summ), 0)
           FROM "Payment" AS p
           JOIN "Payee" AS py ON p.fk_payee = py.ID_payee
           WHERE py.fk_contragent = c.ID_contragent
             AND py.is_contragent = 1
             AND p.status IN (:status_unpaid, :status_pending)
       ) AS unpaid_total
FROM "Contragent" AS c
WHERE (
    SELECT COALESCE(SUM(p2.summ), 0)
    FROM "Payment" AS p2
    JOIN "Payee" AS py2 ON p2.fk_payee = py2.ID_payee
    WHERE py2.fk_contragent = c.ID_contragent
      AND py2.is_contragent = 1
      AND p2.status IN (:status_unpaid, :status_pending)
) > 0;


-- query_38. Бронирования в переданном периоде через CTE-вложенный запрос.
-- Параметры: :period_start, :period_end.
WITH bounds AS (
    SELECT :period_start AS start_date,
           :period_end AS end_date
)
SELECT b.*
FROM "Booking" AS b
CROSS JOIN bounds
WHERE b.date_start_bookig >= bounds.start_date
  AND b.date_start_bookig < bounds.end_date;


-- ============================================================================
-- 4. ЗАПРОСЫ, КОТОРЫЕ НЕЛЬЗЯ КОРРЕКТНО СОСТАВИТЬ ПО ТЕКУЩЕЙ СХЕМЕ
-- ============================================================================
-- query_8: нет журнала услуг, количества и даты оказания.
-- query_15: нет даты оказания услуг.
-- query_18: нет количества и зафиксированной цены услуги.
-- query_19: нет даты, количества и истории стоимости услуг.
-- query_26: нет прямой связи Settlement с организацией-плательщиком.
-- query_31: нет таблицы типов койко-мест.
-- query_35: нет истории доступности койко-мест.
-- query_36: нет прямой связи проживания с организацией.
-- query_37: нет зафиксированного тарифа и начислений за услуги.


-- ============================================================================
-- ПРИМЕРЫ ЗНАЧЕНИЙ ПАРАМЕТРОВ
-- ============================================================================
-- query_4:
--   :selected_date = '2026-12-10'
-- query_6:
--   :moment = '2026-12-07 12:00:00'
-- query_32:
--   :period_start = '2026-12-10'
--   :period_end = '2026-12-15'
--   :period_start_datetime = '2026-12-10 00:00:00'
--   :period_end_datetime = '2026-12-15 00:00:00'
