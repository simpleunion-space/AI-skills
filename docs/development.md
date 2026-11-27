# Разработка

Для проверок на Windows, Linux и macOS требуются Docker Engine и Docker Compose.
В Dockerfile заданы версионные выпуски Python, Git, GitHub CLI и PowerShell.
Системные пакеты устанавливаются из подписанного снимка Debian.
Версии Python-зависимостей закреплены в `tools/docker/requirements.lock`.
Compose пересобирает образ перед запуском сервиса с кешем Docker, поэтому
изменения Dockerfile и lock-файла применяются при следующем запуске.

В workflow используйте майорные теги действий, например `@v4`. Два нативных
действия GitVerse Pages используют `@v1.0.0` по документации площадки. Для
Docker-образов допустимы тег версии и `latest`.

| Действие | Команда | Результат |
| --- | --- | --- |
| Verify | `docker compose -f tools/docker/verify.yaml run --rm verify` | Базовый контракт и структура проекта |
| Tests | `docker compose -f tools/docker/tests.yaml run --rm tests` | Валидаторы, тесты, линтеры и строгие сборки двух сайтов |
| Build | `docker compose -f tools/docker/build.yaml run --rm build` | ZIP, manifest, `SHA256SUMS` в `build/catalog` и сайт в `build/site` |
| Workspace | `docker compose -f tools/docker/compose.yaml up -d workspace` | Интерактивный контейнер с рабочим деревом |

Публичный `verify` вызывает `verify_template.py` для проверки обычных путей из
`templates.json`, незаменённых токенов и обоих Git diff. В дереве без
метаданных Git проверка сообщает о пропуске Git diff. Затем `verify`
проверяет обязательные материалы ai-skills, включая шаблоны SKILL и журнала
навыка и актуальность `source-sha256` английского шаблона журнала.

`tests` проверяет навыки, переводы и changelog, запускает pytest, строгие
MkDocs-сборки для GitHub и GitVerse, Ruff и yamllint. Английские пары хранят
SHA-256 русских исходников. При ошибке окончания строк сначала сохраните
документы с LF. После редактирования перевода пересчитайте `source-sha256`.

`build` копирует входные файлы в один временный снимок и собирает из него
`build/catalog` и `build/site`. Оба результата готовятся на том же томе.
Одна блокировка действует от восстановления и снимка до замены. Сборка
записывает журнал замены, сохраняет предыдущие
каталоги и устанавливает новые. При ошибке восстанавливаются прежние
результаты. Если процесс остановился во время замены, следующий `build`
восстановит их перед новой сборкой и уберёт свои незавершённые staging-каталоги.
Если восстановление завершилось ошибкой,
диагностика укажет на журнал. Сохраните журнал и его staging-каталог для
ручного восстановления.

На Linux и macOS для фасада `make -f make/Makefile` требуются GNU Make и
Python 3 на хосте. Цели `verify`, `build`, `tests`, `up` и `down` используют
те же Compose-конфигурации. Первые три команды Make сохраняют
отчёт в `reports/<действие>/`. Чтобы остановить workspace без Make,
выполните `docker compose -f tools/docker/compose.yaml down`.

## Обновление базового шаблона

Первичное подключение использует эталон `base` из Git-тега
`repo-templates` `v1.0.6`. Источник `release`, параметры генерации и
обязательные пути записаны в `templates.json`. Updater управляет
`make/common.mk` и `tools/scripts/run_compose.py` и обновляет запись
шаблона в `templates.json` при применении.

Из отдельной рабочей копии `repo-template` с доверенными локальными тегами
запустите команды ниже. `PROJECT` — абсолютный путь к ai-skills.
Значение `1.0.6` планирует проверку текущего базового шаблона. Для перехода
укажите в `template_version` выбранный более новый тег без `v`.

```sh
template_version=1.0.6
make -f make/Makefile update-plan PROJECT="/path/to/ai-skills" TO="$template_version"
make -f make/Makefile update-apply PROJECT="/path/to/ai-skills" PLAN="/path/to/plan.json"
make -f make/Makefile update-recover PROJECT="/path/to/ai-skills"
```

Сначала изучите план из `.tmp/template-update/` и отчёт из
`reports/template-update/`. Сопоставьте обязательные пути нового выпуска с
проектом. Применение запускайте вручную на чистом дереве после ревью плана.
При прерывании выполните `update-recover` перед следующей попыткой
применения. После восстановления или обновления проверьте diff и выполните
Compose-проверки. [Документация updater](https://github.com/simpleunion-space/repo-templates/blob/v1.0.6/docs/template-update.md)
