щз# Структура базы данных HostelCRM

Источник описания: `model.py` и SQLAlchemy-модели проекта.

Рабочая база данных приложения:

```text
C:\Users\<пользователь>\.HostelCRM\database.db
```

## Обозначения

- `PK` — первичный ключ. Обычно можно не задавать вручную: SQLite создаёт его автоматически.
- `FK` — внешний ключ на другую таблицу.
- `NOT NULL` — обязательное поле.
- `NULL` — необязательное поле.
- `CHAR(n)` — строка длиной до `n` символов.
- `TEXT` — строка произвольной длины.
- `DATE` — дата в формате `YYYY-MM-DD`.
- `DATETIME` — дата и время в формате `YYYY-MM-DD HH:MM:SS`.
- `NUMERIC` — число с десятичной частью.

## Порядок генерации тестовых данных

Создавайте связанные данные в следующем порядке:

1. `Agent`
2. `Adress`
3. `Contract`
4. `Requisites`
5. `Tarif`
6. `Service`
7. `Guest`
8. `Contragent`
9. `Room`
10. `Bed`
11. `Payee`
12. `Booking`
13. `Settlement`
14. `Payment`

Сначала создаются записи, на которые ссылаются внешние ключи. Значения `FK` должны совпадать с существующими `ID` связанных записей.

---

## 1. Guest — гости

Таблица: `Guest`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_guest` | INTEGER | PK | Идентификатор гостя |
| `FIO` | CHAR(40) | Да | Фамилия, имя, отчество |
| `date_born` | DATE | Да | Дата рождения |
| `seria_pasport` | CHAR(4) | Да | Серия паспорта, например `0001` |
| `number_pasport` | CHAR(6) | Да | Номер паспорта, например `189275` |
| `who_gave` | CHAR(30) | Да | Кем выдан паспорт |
| `date_issue` | DATE | Да | Дата выдачи паспорта |
| `registration` | CHAR(100) | Да | Адрес регистрации |
| `citizenship` | CHAR(15) | Да | Гражданство |
| `contact_phone` | CHAR(15) | Нет | Телефон |

Рекомендуемый логический ключ для поиска дублей:

```text
seria_pasport + number_pasport
```

---

## 2. Agent — контактные лица компаний

Таблица: `Agent`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_agent` | INTEGER | PK | Идентификатор контактного лица |
| `FIO` | CHAR(40) | Да | ФИО контактного лица |
| `contact_title` | TEXT | Да | Должность |
| `contact_phone` | CHAR(15) | Нет | Телефон |

Связи:

- `Contragent.fk_agent` → `Agent.ID_agent`
- Для одного `Agent` предусмотрена одна связанная запись `Contragent`.

---

## 3. Adress — адреса

Таблица: `Adress`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_address` | INTEGER | PK | Идентификатор адреса |
| `post_index` | TEXT | Да | Почтовый индекс |
| `subject` | CHAR(40) | Да | Регион/субъект |
| `city` | CHAR(20) | Да | Город |
| `street` | TEXT | Нет | Улица |
| `house` | TEXT | Нет | Дом/корпус/квартира |

Одна запись `Contragent` использует два адреса:

- `Contragent.fk_address` → `Adress.ID_address`
- `Contragent.fk_correspondenceAddress` → `Adress.ID_address`

---

## 4. Contract — договоры

Таблица: `Contract`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_contract` | INTEGER | PK | Идентификатор договора |
| `contact_name` | TEXT | Да | Название/номер контакта или договора |
| `date_start` | DATE | Да | Дата начала; по умолчанию текущая дата |
| `date_finish` | DATE | Нет | Дата окончания |
| `status` | CHAR(10) | Нет | Статус договора |

Связь:

- `Contragent.fk_contact` → `Contract.ID_contract`
- Один договор может быть связан только с одним контрагентом.

---

## 5. Requisites — банковские реквизиты

Таблица: `Requisites`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_requisites` | INTEGER | PK | Идентификатор реквизитов |
| `fk_contragent` | TEXT | Да | Связанная организация/значение контрагента |
| `requisites_score` | CHAR(20) | Да | Расчётный счёт |
| `BIK` | CHAR(9) | Да | БИК |
| `correspondent_scope` | CHAR(20) | Да | Корреспондентский счёт |
| `name_bank` | CHAR(200) | Нет | Название банка |

Связь:

- `Contragent.fk_requisites` → `Requisites.ID_requisites`

Примечание: поле `fk_contragent` в модели имеет тип `TEXT` и не объявлено как `ForeignKey`, несмотря на название.

---

## 6. Service — услуги

Таблица: `Service`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_service` | INTEGER | PK | Идентификатор услуги |
| `name` | CHAR(30) | Да | Название услуги |
| `type_services` | CHAR(30) | Нет | Тип услуги |
| `discription` | CHAR(100) | Нет | Описание услуги |
| `cost` | NUMERIC | Нет | Стоимость |

Связь:

- `Settlement.fk_services` → `Service.ID_service`

Пример названий услуг для тестов:

```text
Проживание
Смена белья
Дополнительная койка
Туристический налог
```

---

## 7. Tarif — тарифы

Таблица: `Tarif`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_tarif` | INTEGER | PK | Идентификатор тарифа |
| `date_start_tarif` | DATE | Да | Дата начала тарифа; по умолчанию текущая дата |
| `cost` | INTEGER | Нет | Стоимость |
| `date_finisg_tarif` | DATE | Нет | Дата окончания тарифа |
| `conditions` | CHAR(100) | Нет | Условия тарифа |

Связь:

- `Room.tarif` → `Tarif.ID_tarif`
- В текущей модели у одного тарифа предусмотрена одна комната.

---

## 8. Contragent — контрагенты/компании

Таблица: `Contragent`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_contragent` | INTEGER | PK | Идентификатор контрагента |
| `code_company` | TEXT | Да | Внутренний код компании |
| `company_name` | TEXT | Да | Полное название компании |
| `OGRN` | TEXT | Да | ОГРН |
| `INN` | TEXT | Да | ИНН |
| `KPP` | TEXT | Да | КПП |
| `fk_agent` | INTEGER | Да, FK | → `Agent.ID_agent` |
| `fk_contact` | INTEGER | Да, FK | → `Contract.ID_contract` |
| `fk_address` | INTEGER | Да, FK | → `Adress.ID_address` |
| `fk_correspondenceAddress` | INTEGER | Да, FK | → `Adress.ID_address` |
| `fk_requisites` | INTEGER | Да, FK | → `Requisites.ID_requisites` |
| `short_company_name` | TEXT | Нет | Краткое название |
| `branch` | TEXT | Нет | Филиал |
| `contact_phone` | CHAR(15) | Нет | Телефон |
| `contact_email` | TEXT | Нет | E-mail |

Ограничения:

- `fk_agent` уникален.
- `fk_contact` уникален.
- Одна компания требует заранее созданные `Agent`, `Contract`, два `Adress` и `Requisites`.

Важно: одного поля `Компания` из `РЕГИСТРАЦИЯ.json` недостаточно для безопасного создания `Contragent`, потому что обязательны ОГРН, ИНН, КПП и связанные записи.

---

## 9. Room — комнаты

Таблица: `Room`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_room` | INTEGER | PK | Идентификатор комнаты |
| `number_room` | INTEGER | Да | Номер комнаты |
| `count_bed` | INTEGER | Да | Количество мест |
| `tarif` | INTEGER/FK | Да | → `Tarif.ID_tarif` |

Ограничение текущей модели:

- `tarif` уникален, поэтому один тариф нельзя назначить нескольким комнатам.

---

## 10. Bed — места в комнате

Таблица: `Bed`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_bed` | INTEGER | PK | Идентификатор места |
| `fk_room` | INTEGER | Да, FK | → `Room.ID_room` |
| `number_bed` | INTEGER | Да | Номер места внутри комнаты |

Ограничение текущей модели:

- `fk_room` уникален, поэтому в текущей схеме в одной комнате можно создать только одну запись `Bed`.
- Это противоречит полю `Room.count_bed` и данным `РЕГИСТРАЦИЯ.json`, где в одной комнате могут быть места 1, 2, 3 и т. д.
- Для полноценного импорта мест потребуется убрать уникальность с `Bed.fk_room` и изменить связь `Room.Bed` на список.

---

## 11. Payee — плательщики

Таблица: `Payee`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_payee` | INTEGER | PK | Идентификатор плательщика |
| `fk_guest` | INTEGER/FK | Да | → `Guest.ID_guest` |
| `is_contragent` | NUMERIC | Да | Признак плательщика-контрагента |
| `fk_contragent` | INTEGER/FK | Да | → `Contragent.ID_contragent` |

Даже если плательщик — физическое лицо, поле `fk_contragent` всё равно объявлено обязательным. Для тестовых данных нужно указать существующий `Contragent`.

---

## 12. Booking — бронирования/проживания

Таблица: `Booking`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_booking` | INTEGER | PK | Идентификатор бронирования |
| `fk_guest` | INTEGER | Да, FK | → `Guest.ID_guest` |
| `fk_bed` | INTEGER | Да, FK | → `Bed.ID_bed` |
| `date_start_bookig` | DATE | Да | Дата заезда |
| `date_finish_booking` | DATE | Да | Дата выезда |
| `status` | CHAR(15) | Нет | Статус |

Пример статусов:

```text
Забронировано
Заселён
Завершено
Незаезд
Отменено
```

Время заезда и выезда в этой таблице не хранится — только календарная дата.

---

## 13. Settlement — проживание и услуга

Таблица: `Settlement`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_settlement` | INTEGER | PK | Идентификатор проживания |
| `fk_booking` | INTEGER | Да, FK | → `Booking.ID_booking` |
| `date_start_settlement` | DATETIME | Да | Начало проживания |
| `fk_services` | INTEGER/FK | Да | → `Service.ID_service` |
| `date_finish_settlement` | DATETIME | Нет | Окончание проживания |
| `count_night` | INTEGER | Нет | Количество ночей |

Ограничение:

- `fk_booking` уникален, поэтому для одного бронирования разрешена только одна запись `Settlement`.

---

## 14. Payment — платежи

Таблица: `Payment`

| Поле | Тип | Обязательное | Описание |
|---|---|---:|---|
| `ID_payment` | INTEGER | PK | Идентификатор платежа |
| `fk_stay` | INTEGER | Да, FK | → `Settlement.ID_settlement` |
| `date_pay` | DATETIME | Да | Дата и время оплаты |
| `summ` | NUMERIC | Да | Сумма |
| `type_pay` | CHAR(15) | Да | Тип оплаты |
| `fk_payee` | INTEGER | Да, FK | → `Payee.ID_payee` |
| `status` | TEXT | Нет | Статус платежа |

Пример типов оплаты:

```text
Наличные
Карта
Перевод
Безналичный
```

Пример статусов:

```text
Создан
Оплачен
Отменён
Возврат
```

---

# Сводка внешних ключей

| Таблица и поле | Ссылается на |
|---|---|
| `Contragent.fk_agent` | `Agent.ID_agent` |
| `Contragent.fk_contact` | `Contract.ID_contract` |
| `Contragent.fk_address` | `Adress.ID_address` |
| `Contragent.fk_correspondenceAddress` | `Adress.ID_address` |
| `Contragent.fk_requisites` | `Requisites.ID_requisites` |
| `Room.tarif` | `Tarif.ID_tarif` |
| `Bed.fk_room` | `Room.ID_room` |
| `Payee.fk_guest` | `Guest.ID_guest` |
| `Payee.fk_contragent` | `Contragent.ID_contragent` |
| `Booking.fk_guest` | `Guest.ID_guest` |
| `Booking.fk_bed` | `Bed.ID_bed` |
| `Settlement.fk_booking` | `Booking.ID_booking` |
| `Settlement.fk_services` | `Service.ID_service` |
| `Payment.fk_stay` | `Settlement.ID_settlement` |
| `Payment.fk_payee` | `Payee.ID_payee` |

# Минимальный комплект для тестирования импорта регистрации

Для проверки `backend/json_import.py` достаточно создать:

1. `Tarif`
2. `Room`, ссылающуюся на этот `Tarif`
3. `Bed`, ссылающуюся на `Room`
4. `РЕГИСТРАЦИЯ.json` с корректными данными гостя, комнаты, места и дат

Пример соответствия строки регистрации:

```json
{
  "ФИО": "Иванов Иван Иванович",
  "Дата рождения": "1990-05-12T00:00:00",
  "Паспорт серия": 1234,
  "Паспорт номер": 567890,
  "Кем выдан": "МВД России",
  "Дата выдачи": "2010-06-20T00:00:00",
  "Адрес регистрации": "г. Петрозаводск, ул. Ленина, д. 1",
  "Телефон": "79991234567",
  "Гражданство": "РФ",
  "Комната": 3,
  "Место": 1,
  "Дата заезда": "2026-10-07T00:00:00",
  "Дата выезда": "2026-10-10T12:00:00"
}
```

В текущей реализации импорт:

- добавляет гостя в `Guest`;
- добавляет бронирование в `Booking`, если соответствующие `Room` и `Bed` уже есть;
- не создаёт автоматически `Contragent`, `Payee`, `Settlement` и `Payment`.
