# Здача етапу 2

- [ ] Запущено сервер та перевірено демонстраційні запити.
- [x] Опубліковано гілку `stage-02`.
- [x] Створено [Pull Request №2](https://github.com/illialen/TaskTracker/pull/2) із `stage-02` у `main`.
- [ ] Після погодження об’єднано Pull Request з `main`.
- [ ] Гілка `stage-02` залишилася на GitHub.
- [ ] Записано відеодемонстрацію з озвученням до 5 хвилин.
- [ ] Прикріплено `report.txt`, посилання на Pull Request або гілку та відео.
- [ ] Прикріплено діалог із ШІ.
- [ ] Роботу здано в Google Classroom.

## Дії після погодження публікації

Команди з каталогу Git-репозиторію `tt`:

```powershell
git push -u origin stage-02
gh pr create --base main --head stage-02 --fill
```

Якщо GitHub CLI недоступний, відкрийте [TaskTracker на GitHub](https://github.com/illialen/TaskTracker), перейдіть до **Pull requests → New pull request**, виберіть **base: main**, **compare: stage-02** та натисніть **Create pull request**. Скопіюйте URL створеного Pull Request. Після погодженого об’єднання залиште гілку на GitHub.

Для здачі збережіть діалог поточного етапу засобом експорту чату, якщо він доступний у меню. Також можна вручну скопіювати повідомлення про етап 2 у текстовий файл для Classroom. Перед прикріпленням приберіть приватні дані, якщо вони є.
