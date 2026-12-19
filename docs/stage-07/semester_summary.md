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
| 7 | Google OIDC, керування секретами, ліміти й валідація. Після входу через Google профіль і список задач повернули HTTP 200. [PR №7](https://github.com/illialen/TaskTracker/pull/7) |

Усі сім етапів реалізовано в одному застосунку FastAPI з SQLite й міграціями Alembic.
Підсумкова перевірка охопила 74 автоматичні тести й вхід у браузері через Google.
