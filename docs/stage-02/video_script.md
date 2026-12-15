# Відеодемонстрація етапу 2

План на 4 хвилини 45 секунд. Підготуйте тіла запитів та дві вкладки термінала до початку запису.

## Підготовка поза записом

У VS Code відкрийте `C:\Users\illya\Desktop\TaskTracker\tt`, а у вбудованому PowerShell виконайте:

```powershell
$demoDb = Join-Path $env:TEMP ("tasktracker-demo-" + [guid]::NewGuid().ToString("N") + ".db")
$env:DATABASE_URL = "sqlite:///$($demoDb.Replace('\', '/'))"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Відкрийте [Swagger UI](http://127.0.0.1:8000/docs). У блоці **Users** розгорніть **GET /users**, натисніть **Try it out**, потім **Execute**. Збережіть `id` користувача **Demo Manager** як `MANAGER_ID`. У кожному JSON замініть рядок із фігурними дужками разом із лапками на фактичне число. Для маршруту з ID вводьте число у поле `project_id` або `task_id`.

У другому терміналі підготуйте команди з блоку 03:55. Відкрийте у VS Code `README.md`, `app/repositories/task.py`, `docs/stage-02/demo_requests.json` та `docs/stage-02/verification.md`. Якщо вже створено Pull Request, відкрийте його у вкладці браузера. Для кожної дії в Swagger відкрийте вказаний метод, натисніть **Try it out**, заповніть поля й натисніть **Execute**.

## 00:00–00:20 · Вступ

Покажіть `README.md` та вкладку Swagger UI.

**Сказати.** «Я показую другий етап TaskTracker. Це монолітний API на FastAPI і SQLite. У Swagger видно операції створення, читання, оновлення та видалення проєктів і задач».

## 00:20–01:00 · Створення

У **POST /projects** вставте:

```json
{
  "name": "Лабораторний проєкт",
  "description": "Демонстрація CRUD",
  "manager_id": "{{MANAGER_ID}}"
}
```

Очікується **201**. Збережіть `id` відповіді як `PROJECT_ID`. Покажіть вкладений об’єкт `manager`.

У **POST /tasks** вставте:

```json
{
  "title": "Підготувати демонстрацію",
  "description": "Перевірити API у Swagger UI",
  "status": "todo",
  "priority": "high",
  "project_id": "{{PROJECT_ID}}",
  "assignee_id": "{{MANAGER_ID}}"
}
```

Очікується **201**. Збережіть `id` відповіді як `TASK_ID`.

**Сказати.** «Спочатку створюю проєкт і використовую його ID для нової задачі. API перевіряє наявність проєкту і виконавця перед записом».

## 01:00–01:50 · Читання й оновлення

Виконайте **GET /tasks/{task_id}** з `TASK_ID`. Очікується **200**, статус `todo` і вкладені `project` та `assignee`.

У **PUT /tasks/{task_id}** введіть той самий ID і вставте:

```json
{
  "title": "Підготувати демонстрацію",
  "description": "Перевірити API у Swagger UI",
  "status": "done",
  "priority": "high",
  "project_id": "{{PROJECT_ID}}",
  "assignee_id": "{{MANAGER_ID}}"
}
```

Очікується **200** зі статусом `done`.

**Сказати.** «Задача повертається разом із коротким описом проєкту й виконавця. У PUT я передаю повний новий стан і змінюю статус на done».

## 01:50–02:35 · Фільтри, сортування і сторінки

У **GET /tasks** заповніть `status=done`, `priority=high`, `project_id=PROJECT_ID`, `assignee_id=MANAGER_ID`, `sort_by=title`, `order=asc`, `limit=1`, `offset=0`. Очікується **200** із масивом, у якому одна створена задача. Повторіть з `offset=1`. Очікується **200** та `[]`. Щоб показати порядок кількох рядків, очистьте чотири фільтри, поверніть `offset=0`, поставте `limit=20` і порівняйте `asc` та `desc` за назвами. У свіжій базі є ще задача з seed.

**Сказати.** «Фільтри можна комбінувати. Limit задає розмір сторінки, offset — кількість пропущених записів. Зміна порядку сортування змінює послідовність результатів».

## 02:35–03:55 · Вкладені дані, помилки та видалення

1. У **POST /tasks** відправте `{"title":" ","project_id":"{{PROJECT_ID}}"}` після заміни ID. Очікується **422** і `errors` із вказівкою на `title`.
2. У **GET /projects/{project_id}** підставте `PROJECT_ID`. Очікується **200** і масив `tasks` зі створеною задачею.
3. У **DELETE /projects/{project_id}** підставте той самий ID. Очікується **409**.
4. У **DELETE /tasks/{task_id}** підставте `TASK_ID`. Очікується **204** і порожнє тіло.
5. Виконайте **GET /tasks/{task_id}** з тим самим ID. Очікується **404**. Повторне видалення проєкту тепер поверне **204**.

**Сказати.** «Порожній заголовок дає 422. Проєкт із залежною задачею дає 409, тож зв’язані записи зберігаються. Після видалення задачі повторне читання повертає 404. Усі ці помилки мають спільний формат Problem Details».

## 03:55–04:45 · SQL, Ruff і Pull Request

У другому терміналі виконайте:

```powershell
.\.venv\Scripts\python.exe -m scripts.stage_02_queries
.\.venv\Scripts\python.exe -m ruff check .
```

Покажіть рядок `Tasks 10 21 1` і виклик `joinedload` у `app/repositories/task.py`. Перейдіть на сторінку Pull Request із `stage-02` у `main`.

**Сказати.** «Вимірювання охоплює отримання та серіалізацію вкладених даних. Для десяти задач ліниве завантаження дало 21 SQL-запит, а eager loading — один. Статичний аналіз Ruff пройдено. Код і матеріали етапу доступні у Pull Request».

Після запису зупиніть Uvicorn через **Ctrl+C**. Якщо в цьому терміналі до демонстрації не було встановлено `DATABASE_URL`, очистьте змінну командою `Remove-Item Env:DATABASE_URL`. Якщо було інше значення, відновіть його або закрийте демонстраційний термінал.
