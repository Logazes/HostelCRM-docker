# HostelCRM: путеводитель по файлам проекта

HostelCRM состоит из публичного сайта хостела «Сампо» и панели управления. Django принимает запросы, показывает страницы и проверяет права. SQLAlchemy работает с данными хостела: гостями, комнатами, бронями, проживанием и платежами. Ниже описаны файлы текущей версии проекта. Все пути указаны от корня репозитория.

## С чего начать

1. Откройте [simple_django/pages/urls.py](simple_django/pages/urls.py), чтобы узнать, какая функция обрабатывает нужный адрес.
2. Найдите эту функцию в [simple_django/pages/views.py](simple_django/pages/views.py), чтобы понять, что сервер проверяет, читает и записывает.
3. Для изменений интерфейса откройте [simple_django/simple.html](simple_django/simple.html). Для изменений структуры данных смотрите [model.py](model.py).

```text
Открытие главной:
Браузер → config/urls.py → pages/urls.py → views.simple_page → simple.html

Получение данных или сохранение записи:
JavaScript в simple.html → запрос к /api/... → pages/views.py
    → SQLAlchemy Session из backend/db_engine.py → модели из model.py → SQLite
```

## Основной сайт и настройки

| Файл | За что отвечает |
| --- | --- |
| [simple_django/manage.py](simple_django/manage.py) | Точка входа для команд Django: запуск локального сервера, `check`, `migrate`, `createsuperuser`. Корневой `main.py` для запуска не используется. |
| [simple_django/requirements.txt](simple_django/requirements.txt) | Python-зависимости: Django для веб-части, SQLAlchemy для БД, pandas и openpyxl для Excel, defusedxml для безопасной обработки XML при чтении книг. |
| [simple_django/config/settings.py](simple_django/config/settings.py) | Настройки Django: служебная БД, сессии, CSRF, шаблоны, каталоги статики и загрузок, язык, часовой пояс и разрешённые хосты. Для размещения сайта на сервере здесь используются `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` и `DJANGO_ALLOWED_HOSTS`. |
| [simple_django/config/urls.py](simple_django/config/urls.py) | Корневая маршрутизация. Подключает `pages.urls` и настраивает выдачу статических ресурсов и локальных медиа в режиме разработки. |
| [simple_django/config/wsgi.py](simple_django/config/wsgi.py) | Передаёт объект Django-приложения внешнему WSGI-серверу. |
| [simple_django/pages/apps.py](simple_django/pages/apps.py) | Конфигурация приложения `pages`. Файлы `__init__.py` в `config/` и `pages/` обозначают Python-пакеты. |
| [simple_django/pages/urls.py](simple_django/pages/urls.py) | Список адресов страниц и API. Связывает адрес с функцией, но не реализует бизнес-логику. |
| [simple_django/pages/views.py](simple_django/pages/views.py) | Серверные обработчики: выдача страниц и JSON, права доступа, проверка и сохранение броней, управление записями, размещение, финансы и операции с Excel. |
| [simple_django/simple.html](simple_django/simple.html) | **Основной интерфейс** по адресам `/` и `/simple/`. В одном шаблоне находятся HTML, собственные CSS-правила и JavaScript. Гостевая часть содержит каталог, галерею, календарь и анкеты. В административной части находятся таблицы, поиск, фильтры и формы. Tailwind подключён через CDN. Встроенный пример FastAPI не является рабочим сервером проекта. |

## Как проходят основные операции

| Что нужно найти | Где смотреть и что там происходит |
| --- | --- |
| Загрузка каталога и панели | `simple.html:994` (`loadDatabase`) вызывает `/api/database/`. В `pages/views.py:421` (`api_database`) гостю выдаются комнаты и обезличенная доступность; администратор дополнительно получает закрытые данные CRM. |
| Онлайн-бронирование | `simple.html:1340` показывает одну анкету за раз и сохраняет введённое при переходе назад. `simple.html:1501` отправляет анкеты одним запросом на `/api/public/bookings/`. `pages/views.py:455` проверяет данные и доступность, затем в одной транзакции создаёт отдельную бронь и назначает место каждому гостю. |
| Вход и права | `pages/views.py:1199` использует стандартный вход Django. `_api_admin` в `pages/views.py:538` разрешает управление только активному суперпользователю. `simple.html:1153` переключает гостевой и административный экраны, но не выдаёт права сам. Выход обрабатывается в `pages/views.py:1216`. |
| Таблицы и формы админки | `simple.html:1829` переключает вкладки, `simple.html:2233` строит форму записи. `pages/views.py:916` создаёт записи; `pages/views.py:1035` изменяет и удаляет их. |
| Свободные кровати и размещение | `pages/views.py:887` выдаёт свободные места на выбранные даты. `pages/views.py:77` проверяет пересечения с бронями и фактическими проживаниями. `pages/views.py:818` обслуживает схему размещения; её интерфейс обновляется из `simple.html:1681`. |
| Платежи, услуги и финансы | `pages/views.py:760` формирует финансовый отчёт по периоду и обрабатывает сохранение налога. В `simple.html:2034` отображается финансовый раздел. Правила сохранения платежей и услуг находятся в общих обработчиках записей. |
| Сброс, импорт и экспорт CRM | `pages/views.py:668` проверяет права и повторно запрашивает пароль текущего администратора. Экспорт формирует XLSX, а импорт заменяет записи CRM после проверки файла. Учётные записи Django не входят в этот экспорт. |
| Карта сайта | `pages/urls.py:11` подключает `/sitemap/`, `/sitemap.xml` и `/robots.txt`. HTML-карта хранится в отдельном шаблоне; XML и `robots.txt` генерируются в `pages/views.py:1183`. |

## Шаблоны, стили и изображения

| Файл или каталог | За что отвечает |
| --- | --- |
| [pages/templates/pages/login.html](simple_django/pages/templates/pages/login.html) | Отдельная HTML-страница входа `/login/`. Модальное окно входа на главной находится в `simple.html`. |
| [pages/templates/pages/admin.html](simple_django/pages/templates/pages/admin.html) | Упрощённая серверная панель по адресу `/admin/`. Она защищена правами администратора и отличается от интерактивной панели внутри `simple.html`. |
| [pages/templates/pages/home.html](simple_django/pages/templates/pages/home.html) | Прежний шаблон сайта и простой формы бронирования. Текущий маршрут `/` его не использует. Обработчик `/booking/` относится к этой старой форме, а актуальный мастер бронирования использует JSON API. |
| [pages/templates/pages/sitemap.html](simple_django/pages/templates/pages/sitemap.html) | Карта для посетителей со ссылками на номера, бронирование, фотографии и контакты. Ссылка на карту есть в подвале главной. |
| [pages/static/pages/css/style.css](simple_django/pages/static/pages/css/style.css) | Стили компактных шаблонов `home.html`, `login.html` и `admin.html`. Для изменения стилей основной страницы нужно открыть `simple.html`. |
| [pages/static/pages/js/main.js](simple_django/pages/static/pages/js/main.js) | Мобильное меню и ограничения дат старой HTML-формы. Текущий календарь и анкеты реализованы в `simple.html`. |
| [pages/static/pages/img/](simple_django/pages/static/pages/img/) | Статические изображения. `sampo-logo.jpg` используется как логотип, `bg3-upscaled.jpg` как фон сайта, `photo-1.jpg` … `photo-6.jpg` как фотографии галереи. Здесь же лежат ресурсы старого дизайна. |
| `simple_django/media/room-images/` | Загруженные через CRM фотографии комнат. База хранит ссылки и порядок показа, а сами изображения находятся в этой папке. Экспорт таблиц в XLSX не копирует эти файлы. |

## Где хранятся данные

| Файл | За что отвечает |
| --- | --- |
| [backend/db_engine.py](backend/db_engine.py) | Настраивает соединение SQLAlchemy, `Session` и `Base`. Путь к рабочей базе задаёт `HOSTELCRM_DB_PATH`; по умолчанию на Windows это `%USERPROFILE%\.HostelCRM\database.db`. |
| [model.py](model.py) | Объявляет таблицы и связи SQLAlchemy. В конце файла создаёт отсутствующие таблицы и индексы, а также добавляет отдельные недостающие колонки в существующей базе. Это не полноценная система миграций. |
| [simple_django/db.sqlite3](simple_django/db.sqlite3) | **Служебная база Django:** учётные записи, права Django, сессии и другие служебные таблицы. Номера и брони в ней не хранятся. |
| `%USERPROFILE%\.HostelCRM\database.db` | **Рабочая база CRM по умолчанию:** гости, бронь, комнаты, услуги и платежи. Обычно находится вне репозитория. |
| [temp_db.sqlite](temp_db.sqlite) | Отдельная база для проверки SQL-схемы через `import_db.py`. Сайт по умолчанию её не читает. |

Связи в `model.py` проще читать от бронирования: `Room` (комната) содержит `Bed` (койко-места); `Booking` связывает конкретного `Guest` с конкретной кроватью на выбранные даты. `Settlement` описывает фактическое проживание, а `Payment` связывает оплату с проживанием и плательщиком (`Payee`). Веб-каталог дополняют `RoomCatalog` и `RoomImage`. `GuestExtra` хранит заметки о гостях, `PaymentService` связывает платежи с услугами, `FinanceTax` хранит учёт налога по месяцам. Справочники `Contragent`, `Agent`, `Contract`, `Adress`, `Requisites` и `Tarif` описывают организации, контакты, договоры, адреса, реквизиты и тарифы.

## Отдельные скрипты и материалы

Эти файлы не запускаются автоматически при открытии сайта.

| Файл или каталог | За что отвечает |
| --- | --- |
| [backend/parser_xlsm.py](backend/parser_xlsm.py) | Читает листы `HostelCRM_import_data.xlsx` и записывает по JSON-файлу на лист в `backend/text_files/json_out/`. |
| [backend/json_import.py](backend/json_import.py) | Читает подготовленные JSON-файлы из `json_out/` и создаёт или обновляет записи в выбранной рабочей базе SQLAlchemy. Это отдельный способ загрузки данных, не тот же импорт, что кнопка XLSX в админке. |
| [backend/hostel_queries_sqlalchemy.py](backend/hostel_queries_sqlalchemy.py) | Набор аналитических запросов по гостям, заездам, свободным местам и оплатам. Не обслуживает HTTP-маршруты. |
| [backend/orm_function.py](backend/orm_function.py) | Старый вспомогательный модуль для работы с ORM. Текущий сайт его не вызывает. |
| [import_db.py](import_db.py) | Выполняет `backend/text_files/laba1.sql` в `temp_db.sqlite`. Не заполняет рабочую БД сайта. |
| [backend/text_files/laba1.sql](backend/text_files/laba1.sql) и [laba1.dbs](laba1.dbs) | SQL-описание основной схемы и файл проектирования БД. Актуальные модели сайта определены в `model.py`; набор таблиц в SQL-файле может отличаться. |
| [backend/text_files/triggers.sql](backend/text_files/triggers.sql) | SQL-триггеры для ограничений. Django не устанавливает их автоматически в рабочую базу. |
| [backend/text_files/hostel_queries_sqlite.sql](backend/text_files/hostel_queries_sqlite.sql) | Аналитические запросы в виде SQL для запуска отдельно от веб-приложения. |
| [backend/text_files/HostelCRM_import_data.xlsx](backend/text_files/HostelCRM_import_data.xlsx), [book_for_project.xlsx](backend/text_files/book_for_project.xlsx) и [JSON-материалы](backend/text_files/) | Исходная книга для парсера, дополнительные табличные материалы и выгрузки. `json_out/` содержит подготовленные файлы по сущностям. Django не загружает эти файлы автоматически. |
| [DATABASE_STRUCTURE.md](backend/text_files/DATABASE_STRUCTURE.md) и [PHYSICAL_DATABASE_DESCRIPTION.md](backend/text_files/PHYSICAL_DATABASE_DESCRIPTION.md) | Справочники по проектированию БД. При расхождениях с ними для текущего сайта ориентируйтесь на `model.py` и `pages/views.py`. |
| [main.py](main.py) и [_archive/]( _archive/) | `main.py` в корне пуст. В архиве находятся прежние версии скриптов и тестовые SQLite-файлы, не подключённые к сайту. |
| `.venv/`, `.idea/`, `__pycache__/`, `simple_django/staticfiles/` | Локальное окружение, настройки IDE, кэш Python и результат сборки статики. Это не исходники логики сайта. |

## Запуск и проверка

Из корня проекта в активированном виртуальном окружении:

```powershell
python -m pip install -r simple_django/requirements.txt
python simple_django/manage.py migrate
python simple_django/manage.py createsuperuser
python simple_django/manage.py runserver
```

`migrate` готовит служебные таблицы Django; `createsuperuser` нужен при первичной настройке доступа в админку. Для проверки конфигурации используйте `python simple_django/manage.py check`. Загрузка маршрутов Django импортирует `model.py` и может создать или дополнить схему CRM, поэтому для экспериментов задавайте `HOSTELCRM_DB_PATH` на отдельную базу. Перед импортом или сбросом рабочих данных сохраните резервные копии базы и папки `media/`.
