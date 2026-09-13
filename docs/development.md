# Разработка

Все проверки выполняются Docker Compose на Windows, Linux и macOS. Контейнер
содержит Python 3.12, зависимости проекта и линтеры; не запускайте проверки
напрямую из Python на хосте.

| Действие | Команда | Побочные эффекты |
| --- | --- | --- |
| Verify | `docker compose -f tools/docker/verify.yaml run --rm verify` | Локальный образ и кеш Docker; проверяет полный base-контракт, исходники доступны только для чтения |
| Test | `docker compose -f tools/docker/tests.yaml run --rm tests` | Локальный образ и кеш Docker; валидаторы, тесты и линтеры, исходники доступны только для чтения |
| Build | `docker compose -f tools/docker/build.yaml run --rm build` | Локальный образ и кеш Docker; заменяет только `build/catalog` и `build/site` |
| Workspace | `docker compose -f tools/docker/compose.yaml up -d workspace` | Запускает интерактивный workspace с рабочим деревом для явной локальной работы |

Публичный `verify` сначала запускает внутренний `verify-template.sh`: тот
проверяет base-контракт, неразрешённые template tokens и пробелы в Git diff.
Затем `verify` проверяет структуру, конфигурацию и инструменты AiSkills.
`verify-template.sh` не является самостоятельной пользовательской командой.
`tests` проверяет навыки и переводы, запускает pytest, строгую MkDocs-сборку,
Ruff, ShellCheck и yamllint. `build` повторно валидирует навыки и переводы,
затем собирает локальные `build/catalog` и `build/site` без чтения
Git-состояния. Это два независимых артефакта с разными потребителями:
`catalog` — детерминированный машиночитаемый снэпшот каталога навыков (ZIP
дерева `src/skills/`, manifest с хешами содержимого и `SHA256SUMS`); версия,
пересобранная из tag-pinned коммита, прикрепляется к GitHub Release и
потребляется программно — например, skill `create-repository` клонирует
репозиторий-шаблон именно ради содержимого, аналогичного такому каталогу.
`site` — обычный человекочитаемый сайт документации из `docs/`, собранный
MkDocs и публикуемый в GitHub Pages; он не является GitHub Release и не
предназначен для программного потребления.

На Linux и macOS `make -f make/Makefile verify`, `build`, `tests`, `up` и
`down` — фасад тех же Compose-команд. На Windows используйте Compose-команды
напрямую. Секреты не требуются. Если будущий навык будет обращаться к внешнему
сервису, документируйте его переменные окружения и безопасный откат в самом
навыке.
