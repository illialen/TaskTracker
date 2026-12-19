# Перевірки етапу 6

| Перевірка | Результат |
| --- | --- |
| Анонімний і автентифікований запит | 401 і 403 розмежовано, Problem Details збережено |
| RBAC і належність | Адміністратор має повний доступ. Менеджер має доступ до власного проєкту. Учасник має доступ до призначеної задачі |
| Ресурси | Перевірено списки й вкладені задачі, перенесення задачі, вкладення, коментарі, фоновий звіт і зміну ролі |
| Обробка тексту | Звичайний текст із кутовими дужками віддано як JSON із nosniff. Зайві поля повертають 422 |
| CORS | Дозволений origin отримав 200 і точний ACAO. Сторонній origin отримав 400 без ACAO |
| HTTPS | Перевірено перенаправлення 307 у prod. Через Uvicorn із тимчасовим сертифікатом, явно довіреним тестовим клієнтом, отримано HTTPS 200 і HSTS `max-age=31536000` |
| Код і БД | 59 тестів, Ruff, Alembic 0003, незмінний SHA-256 основної SQLite |

Заголовки, права й коди в готовій сторінці зафіксовано через реальні
HTTP-запити до Uvicorn на тимчасовій базі. У pytest залишилось одне
попередження AnyIO у TestClient. Нової міграції етап не потребує.

Джерела — [OWASP Authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html),
[OWASP CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html),
[FastAPI CORS](https://fastapi.tiangolo.com/tutorial/cors/).
