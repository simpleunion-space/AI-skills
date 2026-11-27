# ai-skills

Репозиторий содержит переносимые навыки для ИИ-агентов. Канонические исходники
навыков находятся в `src/skills`; они совместимы со стандартом Agent Skills и
могут подключаться к Codex и Claude Code без дублирования содержимого.

[GitHub Pages](https://simpleunion-space.github.io/ai-skills/) ·
[GitHub Releases](https://github.com/simpleunion-space/ai-skills/releases)

## Структура

- `src/skills` — каталог готовых навыков.
- `src/templates` — шаблоны и справочные материалы для авторов навыков.
- `make` — фасад Docker Compose для Linux и macOS.
- `tools` — локальные валидаторы структуры и переводов.
- `tools/scripts` — внутренние сценарии проверки и сборки, запускаемые в контейнере.
- `tools/docker` — Docker Compose-точки входа для проверки, сборки и workspace.
- `tests` — автоматические проверки и фикстуры.
- `docs` — подробная документация.
- [CHANGELOG.md](CHANGELOG.md) — история версий каталога. У каждого навыка
  есть своя версия и пара журналов `CHANGELOG.md` и `CHANGELOG_EN.md`.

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

Compose собирает проверочный образ перед запуском и переиспользует кеш Docker.
Исходное дерево монтируется в проверочные контейнеры только для чтения.
`build` создаёт `build/catalog` и `build/site` из одного снимка рабочего
дерева: локальный ZIP навыков, manifest, `SHA256SUMS` и статический сайт.
На Linux и macOS с GNU Make и Python 3 на хосте доступны цели `verify`,
`tests`, `build`, `up` и `down` через `make -f make/Makefile`.

Публичный `verify` проверяет контракт `base` из `templates.json`, затем
структуру и инструменты ai-skills. Порядок обновления описан в
[документации разработчика](docs/development.md).

## Подключение навыка

Скопируйте папку нужного навыка из `src/skills/<skill-name>` в
`.agents/skills/` рабочего репозитория для Codex либо в `.claude/skills/` для
Claude Code. Подробнее — в [инструкции по подключению](docs/installation.md).

Первый навык, [create-repository](src/skills/create-repository/SKILL.md), создаёт проекты
из GitHub-тега `v1.0.6` каталога `repo-templates`. Для генерации нужны Git и
Python 3.12.

Русская документация является исходной. При её изменении обновляйте английскую
пару с суффиксом `_EN` в той же задаче.

Изменения записываются под номером версии SemVer. Версии навыков меняются
независимо от тега каталога.

## Площадки

[GitHub](https://github.com/simpleunion-space/ai-skills) ·
[GitVerse](https://gitverse.ru/simpleunion-space/ai-skills) ·
[GitFlic](https://gitflic.ru/project/simpleunion-space/ai-skills)

Сайт каталога публикуется на [GitHub Pages](https://simpleunion-space.github.io/ai-skills/)
и [GitVerse Pages](https://simpleunion-space.gitverse.site/ai-skills/).
Архивы каталога и аттестации публикуются в
[GitHub Releases](https://github.com/simpleunion-space/ai-skills/releases).

[Баг](docs/issue-templates/Bug.md) · [Фича](docs/issue-templates/Feature.md) ·
[Запрос на слияние](.github/PULL_REQUEST_TEMPLATE.md) ·
[GitHub Issue Forms](https://github.com/simpleunion-space/ai-skills/issues/new/choose)

Порядок публикации и работы с шаблонами описан в [настройке площадок](docs/hosting.md).
