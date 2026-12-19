# TaskTracker — система керування задачами

ОК20 «Розробка клієнт-серверних застосунків», варіант 2. Етап 7.

## Стек
Python 3.11+ (етап 2 перевірено на 3.14.7), FastAPI, Pydantic, SQLAlchemy 2, Alembic, SQLite.
SQLite не потребує окремого сервера БД. API є монолітним застосунком.

## Запуск з нуля (Windows PowerShell)
Виконуйте з каталогу, де лежать `alembic.ini` і `requirements.txt`.
У локальній структурі `TaskTracker\tt` цей каталог — `tt`.
Якщо команда `py` недоступна,
замініть її на `python` (потрібен Python 3.11+).

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

- http://127.0.0.1:8000/health — стан API та з'єднання з БД.
- http://127.0.0.1:8000/projects — список проєктів через сервіс і репозиторій.
- http://127.0.0.1:8000/tasks — список задач із проєктами та виконавцями.
- http://127.0.0.1:8000/docs — автоматичний інтерфейс FastAPI для запитів.
- `app.seed` необов'язковий: додає демонстраційні дані, повторний запуск не дублює їх.
- Зупинка сервера: Ctrl+C.

## Конфігурація
`DATABASE_URL` — необов'язкова змінна оточення; типове значення
`sqlite:///./tasktracker.db`. Наприклад, у PowerShell:

```powershell
$env:DATABASE_URL = 'sqlite:///./demo.db'
```

Використовуйте однакове значення для міграцій і запуску сервера.
Локальні БД, віртуальне середовище та `.env` виключені з Git.

## Модель даних
![ER-діаграма](docs/er.png)

- User: ім'я, унікальна пошта, роль (admin / project_manager / member).
- Project: назва, опис, менеджер (User).
- Task: назва, опис, статус, пріоритет, термін, проєкт, виконавець (необов'язковий).
- Comment: текст, задача та автор.
- Attachment: ім'я файлу, шлях до сховища та задача.

Зв'язки: User 1:N Project, User 1:N Task (виконавець може бути відсутнім),
Project 1:N Task, Task 1:N Comment, User 1:N Comment, Task 1:N Attachment.
ER-діаграма також доступна у `docs/er.png`, джерело — `docs/er.dot`.

## Архітектура
```text
HTTP GET /projects
    -> app/routers/projects.py (контролер)
    -> app/services/project.py (сервіс)
    -> app/repositories/project.py (репозиторій)
    -> app/models.py / app/database.py (ORM та БД)
```
`migrations/versions/0001_initial_schema.py` — перша міграція.
Схема створюється саме Alembic, а не автоматичним create_all.

## Перевірка та форматування
```powershell
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```
За потреби для автоматичного форматування:
```powershell
.\.venv\Scripts\python.exe -m ruff check --fix .
.\.venv\Scripts\python.exe -m ruff format .
```

## Що додано на етапі 1
Структура моноліту, перевірка стану API, п'ять сутностей, ER-діаграма,
налаштування БД і першої міграції, контролер, сервіс і репозиторій для читання
проєктів, демонстраційні дані, Ruff для статичного аналізу та форматування.

## Що додано на етапі 2

| Ресурс | Методи | Фільтри колекції | Поля сортування |
| --- | --- | --- | --- |
| `/projects` | `GET`, `POST`; за ID — `GET`, `PUT`, `DELETE` | `manager_id`, `q` (частина назви) | `id`, `name` |
| `/tasks` | `GET`, `POST`; за ID — `GET`, `PUT`, `DELETE` | `status`, `priority`, `project_id`, `assignee_id` | `id`, `title`, `deadline` |
| `/users` | `GET` для пошуку ID менеджера або виконавця | — | ID за зростанням |

Колекції повертають JSON-масив. Параметр `limit` приймає 1–100 (типово 20),
`offset` типово дорівнює 0. Для проєктів і задач доступні `sort_by` та
`order=asc\|desc`; типовий порядок — за ID за зростанням. За рівності ключа
сортування використовується ID за зростанням. Пошук `q` використовує
стандартне порівняння SQLite, яке ігнорує регістр для ASCII.

У деталях проєкту повертаються менеджер і список його задач. У відповіді
задачі — короткі відомості про проєкт і виконавця. Назва містить 1–150
символів після обрізання пробілів, опис — до 4000 символів. Пов’язані ID
мають бути додатними цілими числами. Для терміну передавайте дату й час
ISO 8601. Час без явного зміщення вважається UTC, а час зі зміщенням
перетворюється на UTC. У SQLite значення і JSON-відповідь не містять суфікса
часового поясу.

`PUT` замінює змінювані поля. Пропущені необов’язкові поля відновлюються
до типових значень, а `assignee_id: null` знімає призначення. `POST`
повертає `201`, `DELETE` — `204` без тіла. Відсутній ресурс або
пов’язаний запис повертає `404`, помилка валідації — `422`.
Видалення проєкту із задачами або задачі з коментарями чи вкладеннями
повертає `409`. Помилки мають тип `application/problem+json`
([RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html)).

Перевірка числа SQL-запитів на окремій тимчасовій БД:

```powershell
.\.venv\Scripts\python.exe -m scripts.stage_02_queries
```

Файли етапу — [звіт](docs/stage-02/report.txt),
[сценарій відео](docs/stage-02/video_script.md),
[запити](docs/stage-02/demo_requests.json),
[перевірки](docs/stage-02/verification.md),
[підготовка до захисту](docs/stage-02/defense.md) та
[чекліст здачі](docs/stage-02/submission_checklist.md).
## Що додано на етапі 3

| Метод | Маршрут | Результат |
| --- | --- | --- |
| POST | `/tasks/{task_id}/attachments` | `201` і метадані. Тіло `multipart/form-data`, поле `file` |
| GET | `/tasks/{task_id}/attachments` | `200` і список вкладень задачі |
| GET | `/tasks/{task_id}/attachments/{attachment_id}` | `200` і байти файлу з заголовком `Content-Disposition` |

Дозволено UTF-8 TXT (`text/plain`) та PNG (`image/png`). Перевіряються
розширення, MIME і вміст. Для PNG перевіряється сигнатура. Ліміт файлу —
1 MiB, ліміт multipart-запиту — 1 MiB + 64 KiB. Непідтримуваний тип дає
`415`, перевищення розміру — `413`, відсутній ресурс — `404`.
У БД зберігається внутрішнє ім’я на основі UUID, ім’я файлу та ID задачі.
Файли зберігаються у `uploads/`. Змінна `ATTACHMENT_DIR` дає змогу
вибрати інший каталог, наприклад `$env:ATTACHMENT_DIR = 'C:\Temp\tasktracker-files'`.

[Swagger UI](http://127.0.0.1:8000/docs) та
[OpenAPI JSON](http://127.0.0.1:8000/openapi.json) містять описи, приклади
й коди відповідей. Тести використовують FastAPI TestClient, pytest та
окрему SQLite-базу й каталог файлів на кожен тест. Схема створюється Alembic.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.stage_03_demo
```

Друга команда запускає окремий демонстраційний сервер на
[127.0.0.1:8003/demo/](http://127.0.0.1:8003/demo/), виконує запити й
показує фактичні відповіді та результат тестів. Перший запуск потребує
встановлення `requirements-dev.txt`. Зупинка демонстрації — Ctrl+C.

Матеріали етапу — [звіт](docs/stage-03/report.txt),
[сценарій відео](docs/stage-03/video_script.md),
[приклади запитів](docs/stage-03/demo_requests.json),
[перевірки](docs/stage-03/verification.md),
[підготовка до захисту](docs/stage-03/defense.md) та
[чекліст](docs/stage-03/submission_checklist.md).

## Що додано на етапі 4

| Метод | Маршрут | Результат |
| --- | --- | --- |
| POST | `/projects/{project_id}/reports` | `202`, стан `pending` і заголовок `Location` |
| GET | `/reports/{job_id}` | Стан `pending`, `processing`, `completed` або `failed`. Для готового звіту — підрахунок задач за статусами |
| GET | `/holidays/{country}/{year}` | Публічні свята Nager.Date та джерело `upstream` або `cache` |

Звіт виконується через FastAPI BackgroundTasks у власній сесії SQLAlchemy.
Процес зберігає до 100 статусів і за потреби прибирає найстаріший завершений.
Перезапуск очищує статуси й кеш. Для цієї реалізації запускайте один worker.
Помилки календаря повертають `503` при недоступності або тайм-ауті,
`502` при некоректній відповіді та `404` для невідомого календаря.
У кеші до 128 календарів, ключ складається з країни й року.

### Налаштування

Задавайте змінні оточення напряму або скопіюйте `.env.example` у `.env`
в каталозі `tt`. Змінні оточення мають перевагу над файлами. `.env`
ігнорується Git. Для зовнішнього календаря ключ не потрібен.

| Змінна | Типове значення | Призначення |
| --- | --- | --- |
| `APP_ENV` | `dev` | У `prod` відключено Swagger, OpenAPI та демонстраційну затримку |
| `DATABASE_URL` | `sqlite:///./tasktracker.db` | База для API й Alembic |
| `ATTACHMENT_DIR` | `uploads` | Каталог вкладень |
| `HOLIDAYS_BASE_URL` | `https://nagerholidays.com` | Базова адреса календаря |
| `HOLIDAYS_TIMEOUT_SECONDS` | `3` | Тайм-аут HTTPX |
| `HOLIDAYS_CACHE_SECONDS` | `300` | Час дії запису кешу |
| `REPORT_DEMO_DELAY_SECONDS` | `0` | Пауза лише для демонстрації у dev |

Міграція `0002` додає індекс для фільтрації та сортування задач.
Перший замір на 80 000 синтетичних задачах показав медіану 5,3145 мс
до міграції та 0,0759 мс після, за однакових результатів.
Запуск заміру й окремої сторінки для відео:

```powershell
.\.venv\Scripts\python.exe -m scripts.stage_04_benchmark
.\.venv\Scripts\python.exe -m scripts.stage_04_demo
```

[Демонстрація](http://127.0.0.1:8004/demo/) працює на окремій базі, робить
реальний мережевий виклик і показує результати. Для цього запуску потрібні
dev-залежності та доступ до Nager.Date.

[Звіт](docs/stage-04/report.txt) · [Сценарій відео](docs/stage-04/video_script.md) ·
[Перевірки](docs/stage-04/verification.md) · [Чекліст](docs/stage-04/submission_checklist.md)

## Що додано на етапі 5

| Метод | Маршрут | Результат |
| --- | --- | --- |
| POST | `/auth/register` | `201` і новий обліковий запис із роллю `member` |
| POST | `/auth/login` | `200` і `access_token`, `refresh_token`, `expires_in` |
| POST | `/auth/refresh` | `200` і нова пара. Попередній refresh-токен відкликано |
| POST | `/auth/logout` | `204` після відкликання поточного сеансу |
| GET | `/auth/me` | `200` і профіль, пов’язаний з access JWT |

У Swagger спочатку зареєструйте користувача з паролем від 12 символів,
виконайте `/auth/login` і вставте лише `access_token` у **Authorize**.
Після оновлення замініть JWT у **Authorize**. Проєкти, задачі, користувачі,
вкладення та звіти потребують дійсного Bearer-токена. `/health`, календар,
реєстрація, вхід і refresh доступні без access-токена. Refresh потребує
дійсного refresh-токена у JSON. Роль завантажується із БД при кожному вході до захищених маршрутів.

Дані попередніх етапів збережено міграцією `0003`. Наявні користувачі
зберігають роль і зв’язки, але для входу потрібно зареєструвати обліковий
запис із паролем і новою адресою. Після logout access і refresh токени
поточного сеансу одразу дають `401`. Refresh-токен діє до фіксованого
кінця сеансу. Токени в активному сеансі мають власний строк дії.

| Змінна | Типове значення | Призначення |
| --- | --- | --- |
| `JWT_SECRET` | випадковий ключ процесу в dev | У prod потрібен випадковий ключ від 32 байтів із локального `.env` або змінної оточення |
| `ACCESS_TOKEN_MINUTES` | `15` | Строк дії access JWT |
| `REFRESH_TOKEN_DAYS` | `7` | Строк дії сеансу |

Для нового випадкового ключа в поточному PowerShell:

```powershell
$env:JWT_SECRET = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Для готової сторінки відеозапису з ізольованою базою та замаскованими токенами:

```powershell
.\.venv\Scripts\python.exe -m scripts.stage_05_demo
```

[Демонстрація](http://127.0.0.1:8005/demo/) ·
[Звіт](docs/stage-05/report.txt) · [Сценарій відео](docs/stage-05/video_script.md) ·
[Перевірки](docs/stage-05/verification.md) · [Чекліст](docs/stage-05/submission_checklist.md)

## Що додано на етапі 6

| Роль | Проєкти й задачі | Адміністрування |
| --- | --- | --- |
| `admin` | Доступ до всіх ресурсів і операцій | Перелік користувачів і зміна ролей |
| `project_manager` | Створення власних проєктів, керування їх задачами, призначення виконавців і звіти | Перелік користувачів для призначення |
| `member` | Призначені задачі та проєкти цих задач, зміна статусу, коментарі й робота з вкладеннями доступної задачі | Власний профіль |

Доступ до списків обмежується перед пагінацією. У деталях проєкту учасник
бачить тільки призначені йому задачі. Менеджер не може передати володіння
проєктом або перенести задачу в чужий проєкт. Доступ до звіту повторно
перевіряється за його проєктом. `401` означає недійсний чи відсутній
сеанс, `403` — брак дозволу.

Нові маршрути — `PATCH /users/{user_id}/role`,
`PATCH /tasks/{task_id}/status`, `GET` і `POST /tasks/{task_id}/comments`.
Для початкового адміністратора спочатку зареєструйте акаунт, потім виконайте
з довіреного локального PowerShell із потрібним `DATABASE_URL`:

```powershell
.\.venv\Scripts\python.exe -m scripts.promote_admin '<email зареєстрованого користувача>'
```

Для CORS задайте `CORS_ORIGINS` як список конкретних origins через кому.
Типово дозволено `http://localhost:5173` і `http://127.0.0.1:5173` у dev.
У prod типовий список порожній. Застосунок не використовує cookies для
автентифікації: access JWT передає клієнт у заголовку Authorization, а
refresh-токен у JSON. Такий сеанс не передається браузером автоматично,
тому класичний сценарій CSRF із cookie тут не застосовується.

Для HTTPS у prod встановіть `APP_ENV=prod` та налаштуйте `JWT_SECRET`.
`REQUIRE_HTTPS` типово увімкнено у prod. Uvicorn підтримує сертифікат
і приватний ключ через `--ssl-certfile` та `--ssl-keyfile`. За reverse
proxy передавайте коректний `X-Forwarded-Proto` та налаштуйте
`--forwarded-allow-ips` тільки на довірену адресу проксі. Клієнти
мають відразу звертатися за HTTPS. На HTTPS-відповідях у цьому режимі
додається HSTS. Додаткові заголовки обмежують інтерпретацію змісту
й вбудовування сторінок.

Запуск [готової демонстрації](http://127.0.0.1:8006/demo/):

```powershell
.\.venv\Scripts\python.exe -m scripts.stage_06_demo
```

[Звіт](docs/stage-06/report.txt) · [Сценарій](docs/stage-06/video_script.md) ·
[Перевірки](docs/stage-06/verification.md) · [Чекліст](docs/stage-06/submission_checklist.md)

## Що додано на етапі 7

OAuth працює через Google OpenID Connect Authorization Code Flow із state,
nonce та PKCE S256. Міграція `0004` додає зовнішні ідентичності, спроби
та одноразові квитки. Google-профіль зіставляється за issuer і subject.
Збіг email з локальним акаунтом повертає `409`.

| Змінна | Призначення |
| --- | --- |
| `GOOGLE_CLIENT_ID` | ID Web application у Google Cloud |
| `GOOGLE_CLIENT_SECRET` | Конфіденційний параметр Google Cloud, поза Git |
| `GOOGLE_REDIRECT_URI` | Точний callback URI. Для локальної демонстрації `http://127.0.0.1:8007/auth/google/callback` |
| `MAX_REQUEST_BYTES` | Ліміт HTTP-тіла, типово 2 MiB |

У локальному `.env` заповніть усі три параметри Google, тоді відкрийте
`GET /auth/google/start`. На callback Google ID token перевіряє сервер.
Одноразовий квиток видає локальну пару токенів тільки для запиту з
налаштованого origin. Для HTTPS cookie встановлюється з атрибутом Secure.
Для відлагодження на порту 8000 вкажіть точний callback з портом 8000 у
Google Cloud і в `GOOGLE_REDIRECT_URI`.

Для запитів понад ліміт API повертає `413`, у тому числі для потокового
тіла. Вкладення має окремий ліміт 1 MiB. У production вимкніть access-лог
callback query в Uvicorn (`--no-access-log`) і в проксі. Не зберігайте
секрети у вихідному коді та записах демонстрації.

```powershell
.\.venv\Scripts\python.exe -m scripts.stage_07_demo
```

[Демонстрація](http://127.0.0.1:8007/demo/) ·
[Налаштування Google й ротація секретів](docs/stage-07/google_setup.md) ·
[Сценарій](docs/stage-07/video_script.md) · [Звіт](docs/stage-07/report.txt) ·
[Підсумковий звіт семестру](docs/stage-07/semester_summary.md)

API призначений для локальної демонстрації.
