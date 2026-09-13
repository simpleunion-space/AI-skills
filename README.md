# AiSkills

Репозиторий содержит переносимые навыки для ИИ-агентов. Канонические исходники
навыков находятся в `src/skills`; они совместимы со стандартом Agent Skills и
могут подключаться к Codex и Claude Code без дублирования содержимого.

[![Pages](https://img.shields.io/badge/site-GitHub%20Pages-222222?logo=github)](https://simpleunion-space.github.io/AiSkills/)
[![Release](https://img.shields.io/github/v/release/simpleunion-space/AiSkills)](https://github.com/simpleunion-space/AiSkills/releases)

## Структура

- `src/skills` — каталог готовых навыков.
- `src/templates` — шаблоны и справочные материалы для авторов навыков.
- `make` — фасад Docker Compose для Linux и macOS.
- `tools` — локальные валидаторы структуры и переводов.
- `tools/scripts` — внутренние сценарии проверки и сборки, запускаемые в контейнере.
- `tools/docker` — Docker Compose-точки входа для проверки, сборки и workspace.
- `tests` — автоматические проверки и фикстуры.
- `docs` — подробная документация.

## Проверки

Для всех проверок требуется Docker Engine с Docker Compose. Контейнер содержит
Python 3.12 и зависимости разработки, поэтому запускать проверки напрямую из
Python на хосте не нужно.

На Windows, Linux и macOS используйте одни и те же команды:

```powershell
docker compose -f tools/docker/verify.yaml run --rm verify
docker compose -f tools/docker/tests.yaml run --rm tests
docker compose -f tools/docker/build.yaml run --rm build
```

Первый запуск собирает локальный образ и кеш Docker; исходное дерево
монтируется в проверочные контейнеры только для чтения. `build` записывает
только `build/catalog` и `build/site`: локальный ZIP навыков, manifest,
`SHA256SUMS` и статический сайт. Это snapshot фактического рабочего дерева, а
не GitHub Release. На Linux и macOS те же операции доступны через
`make -f make/Makefile verify`, `tests`, `build`, `up` и `down`.

Публичный `verify` сначала запускает внутренний base preflight
`tools/scripts/verify-template.sh`, затем проверяет структуру и инструменты
AiSkills. `verify-template.sh` не является самостоятельной пользовательской
командой.

## Подключение навыка

Скопируйте папку нужного навыка из `src/skills/<skill-name>` в
`.agents/skills/` рабочего репозитория для Codex либо в `.claude/skills/` для
Claude Code. Подробнее — в [инструкции по подключению](docs/installation.md).

Русская документация является исходной. При её изменении обновляйте английскую
пару с суффиксом `_EN` в той же задаче.

## GitHub

Публичный каталог доступен на
[GitHub Pages](https://simpleunion-space.github.io/AiSkills/). Версии каталога,
готовые архивы и provenance-attestations публикуются в
[GitHub Releases](https://github.com/simpleunion-space/AiSkills/releases).
Для обратной связи доступны только структурированные
[Issue Forms](https://github.com/simpleunion-space/AiSkills/issues/new/choose):
bug report и feature request. Свободные Issues и автоматическая маршрутизация
отключены.
