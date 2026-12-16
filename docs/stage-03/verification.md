# Перевірки етапу 3

| Перевірка | Результат |
| --- | --- |
| Залежності | Чисте Windows-середовище з `requirements-dev.txt`, `pip check` успішний |
| Alembic | `upgrade head` і `alembic check` виконано на окремій демонстраційній БД. Схема `0001` |
| Тестовий набір | 25 тестів пройшли. Starlette видає одне попередження про застарілий псевдонім AnyIO |
| CRUD і регресія | Project і Task, пов’язані записи, фільтри, пагінація, HTTP-коди й перевірка записів після зміни |
| Файли | TXT і PNG, оригінальні байти, список, межа 1 MiB, завеликий файл і multipart-тіло, MIME, двійкові дані під виглядом TXT, назва зі шляхом, спроба прочитати файл іншої задачі, зникнення файлу та очищення після конфлікту |
| HTTP через Uvicorn | Swagger і OpenAPI повернули 200, upload 201, list і download 200, CSV 415, TXT понад ліміт 413. Байти завантаженої копії збіглися |
| Ruff | `ruff check .` і `ruff format --check .` |
| Основна БД | SHA-256 збігся до і після тестування |

Кожен тест використовує окрему SQLite-базу та каталог файлів.
Перевірка PNG підтверджує сигнатуру, а скачування повертає файл як вкладення.
Перевірка загального розміру охоплює і тіло без заголовка Content-Length.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m scripts.stage_03_demo
```
