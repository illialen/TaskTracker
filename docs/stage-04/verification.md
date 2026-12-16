# Перевірки етапу 4

| Перевірка | Що вимірювали |
| --- | --- |
| Конфігурація | Пріоритет змінної оточення над .env, вимкнення Swagger й демонстраційної паузи в prod |
| Фоновий звіт | Через Uvicorn отримано 202 за 4,9 мс, completed через 1323,5 мс. Перевірено дані SQLite і поведінку при відсутньому проєкті |
| Зовнішній API | Реальний перший виклик Nager.Date, cache hit, закінчення TTL, тайм-аут, мережевий збій, порушення формату відповіді |
| SQLite | 80 000 задач, 31 замір після п’яти прогрівів; той самий ORM-запит до й після 0002. Результати рядків збіглися |
| Схема | Міграція 0002, downgrade до 0001, повторне застосування, перевірка Alembic |
| Код | 36 пройдених тестів, Ruff check та Ruff format. Одне попередження AnyIO у TestClient |

Повтор локального заміру:

```powershell
.\.venv\Scripts\python.exe -m scripts.stage_04_benchmark
```

SQLite 3.50.4, замір для готової демонстрації — 5.3664 мс до міграції,
0.1278 мс після. Окремий початковий замір — 5.3145 та 0.0759 мс.
План змінився з `SCAN tasks` і `USE TEMP B-TREE FOR ORDER BY` на
`SEARCH tasks USING INDEX ix_tasks_project_status_deadline`. У готовій
сторінці доступний JSON конкретного запуску. Час вимірюється на рівні SQL,
тому числа не є оцінкою швидкості всього HTTP API.

Інструкції й джерела методів вимірювання та API —
[SQLite EXPLAIN QUERY PLAN](https://sqlite.org/eqp.html),
[FastAPI BackgroundTasks](https://fastapi.tiangolo.com/tutorial/background-tasks/),
[Nager.Date Holiday API](https://nagerholidays.com/api).
