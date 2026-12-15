# TaskTracker — система керування задачами

ОК20 «Розробка клієнт-серверних застосунків», варіант 2. Етап 1.

## Стек
Python 3.11+ (перевірено на 3.13), FastAPI, SQLAlchemy 2, Alembic, SQLite.
SQLite не потребує окремого сервера БД. API є монолітним застосунком.

## Запуск з нуля (Windows PowerShell)
Виконуйте з кореневої папки TaskTracker. Якщо команда `py` недоступна,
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
Повний CRUD, тести, файли, авторизація та інші вимоги реалізуються на наступних
етапах. Поточний API призначено лише для локальної демонстрації.
