# Pull request / Запрос на слияние

## Summary / Описание

<!-- Explain the user-facing change and its motivation. / Опишите изменение для пользователя и его причину. -->

## Verification / Проверки

- [ ] `docker compose -f tools/docker/verify.yaml run --rm verify`
- [ ] `docker compose -f tools/docker/tests.yaml run --rm tests`
- [ ] `docker compose -f tools/docker/build.yaml run --rm build`

## Shared checklist / Общая проверка

- [ ] Changed Russian Markdown has an updated English counterpart and `source-sha256`. / Для изменённого русского Markdown обновлены английская пара и `source-sha256`.
- [ ] The change contains no secrets, production configuration, or generated artifacts. / Изменение не содержит секретов, production-конфигурации или сгенерированных артефактов.

## ai-skills checklist / Проверка ai-skills

- [ ] Skills remain canonical only in `src/skills`. / Навыки остаются каноническими только в `src/skills`.
- [ ] Changed skill behavior has tests and an updated SemVer version. / При изменении поведения навыка обновлены тесты и версия SemVer.
- [ ] `CHANGELOG.md` and `CHANGELOG_EN.md` record the skill changes and their versions in the skill and catalog as applicable. / Журналы `CHANGELOG.md` и `CHANGELOG_EN.md` описывают изменения и версии в навыке и каталоге по применимости.
- [ ] Local `build/catalog` and `build/site` artifacts are generated, not committed. / Локальные артефакты `build/catalog` и `build/site` сгенерированы и не добавлены в Git.
