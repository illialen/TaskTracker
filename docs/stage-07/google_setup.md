# Підключення реального Google OAuth

Демонстрацію перевірено з внутрішнім вебклієнтом Google Auth Platform. Для входу потрібен акаунт тієї самої навчальної організації. На іншому комп’ютері налаштуй власний клієнт за інструкцією нижче.

1. Відкрий [Google Auth Platform → Clients](https://console.cloud.google.com/auth/clients). Вибери наявний Cloud-проєкт або створи окремий для TaskTracker. Якщо консоль просить прийняти умови, рішення прийми самостійно.
2. Налаштуй Branding і Audience. Якщо застосунок у режимі Testing, додай свій Google-акаунт як test user.
3. У **Clients** вибери наявний клієнт TaskTracker або створи **OAuth client ID → Web application**. Додай точний **Authorized redirect URI** нижче. Для чату або відео приховуй Client Secret.

```text
http://127.0.0.1:8007/auth/google/callback
```

4. Запиши три параметри тільки у локальний файл `tt/.env`. Не переписуй уже наявні налаштування інших етапів.

```dotenv
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=http://127.0.0.1:8007/auth/google/callback
```

5. Після перезапуску [демонстрації](http://127.0.0.1:8007/demo/) натисни **Увійти через Google**. Перевір, що сторінка завершення показує `/auth/me 200` і `/tasks 200`.

## Ключі та ротація

Client Secret і JWT_SECRET зберігай у змінних оточення або у локальному `.env` поза Git. Для production застосуй окремий secret store, HTTPS і окремий OAuth-клієнт. Якщо секрет Google потрібно замінити, випусти новий у Google Cloud, онови конфігурацію сервера, перевір новий вхід та відклич старий. Після заміни JWT_SECRET підписи старих access-токенів перестають проходити перевірку. Якщо потрібно одночасно відкликати refresh-сеанси, їх також слід явно відкликати у сховищі сеансів.

Захист журналів: запускай Uvicorn із `--no-access-log` або виключи query для OAuth callback з журналів проксі. Коди, токени й client secret не слід записувати у журнали.

[Офіційна інструкція Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect)
