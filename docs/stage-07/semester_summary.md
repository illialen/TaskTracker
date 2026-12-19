# Підсумковий звіт TaskTracker

ОК20 «Розробка клієнт-серверних застосунків». Варіант №2, студент Лень Ілля Олександрович.

| Етап | Зміст і стан |
| --- | --- |
| 1 | FastAPI, SQLite, Alembic, базова структура й демонстраційні дані. [PR №1](https://github.com/illialen/TaskTracker/pull/1) |
| 2 | CRUD, зв’язки, фільтри, сортування, Problem Details і усунення N+1. [PR №2](https://github.com/illialen/TaskTracker/pull/2) |
| 3 | OpenAPI, інтеграційні тести, приймання та скачування вкладень. [PR №3](https://github.com/illialen/TaskTracker/pull/3) |
| 4 | Фонові звіти, зовнішній календар, кеш і індексація SQLite. [PR №4](https://github.com/illialen/TaskTracker/pull/4) |
| 5 | Argon2id, access JWT, ротація refresh і відкликання сеансу. [PR №5](https://github.com/illialen/TaskTracker/pull/5) |
| 6 | RBAC, контроль доступу до ресурсів, CORS, перевірка TLS та HSTS. [PR №6](https://github.com/illialen/TaskTracker/pull/6) |
| 7 | Підключення Google OIDC, керування секретами, ліміти і валідація. Код і тести підготовлені. Вхід зовнішнього акаунта очікує OAuth-клієнта. [PR №7](https://github.com/illialen/TaskTracker/pull/7) |

Проєкт зберіг єдину SQLite-модель, послідовні міграції та порівнювані
демонстраційні матеріали. Для фінального підтвердження OAuth потрібно
налаштувати клієнт Google і записати реальний вхід.
