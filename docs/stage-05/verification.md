# Перевірки етапу 5

| Перевірка | Результат |
| --- | --- |
| Залежності, Ruff | Встановлення в чистому середовищі, pip check, lint і перевірка форматування |
| Міграція 0003 | Нове розгортання, Alembic check, міграція з наявним користувачем із 0002 |
| Паролі | Argon2id, унікальна адреса без урахування регістру для введених тестових даних, заборона самопризначення ролі |
| Access JWT | Bearer у Swagger, 401 без токена, перевірка підпису, строку дії, аудиторії, типу і сеансу |
| Refresh | У SQLite лише SHA-256, атомарна ротація, одне успішне конкурентне оновлення |
| Вихід | Негайне блокування access і refresh токенів цього сеансу. Інший сеанс працює |
| HTTP | 10 фактичних запитів через Uvicorn із тимчасовою SQLite. Токени замінено позначками в демонстраційних матеріалах |
| pytest | 49 пройдених тестів. Одне попередження AnyIO у TestClient |
| Основна SQLite | SHA-256 збігся до і після |

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m scripts.stage_05_demo
```

Джерела реалізації — [PyJWT](https://pyjwt.readthedocs.io/en/stable/api.html),
[FastAPI](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/) та
[OWASP Password Storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).
