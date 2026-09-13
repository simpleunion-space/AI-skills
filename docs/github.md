# GitHub-интеграция

GitHub используется только для публикации публичного каталога и его версий.
Канонические исходники навыков по-прежнему находятся только в `src/skills`.

## Pages

Каталог публикуется на
[`https://simpleunion-space.github.io/AiSkills/`](https://simpleunion-space.github.io/AiSkills/).
Сайт содержит английскую и русскую версии. Он генерируется из `src/skills` и
документации во временный каталог; сгенерированные страницы не являются
исходниками навыков.

Публикация запускается при изменении `master` и вручную через GitHub Actions.
Workflow собирает сайт и публикует Pages; полный Compose-набор проверок относится
к Release и локальной разработке.

Обычные YAML-файлы workflow используют расширение `.yaml`. Файлы Issue Forms
сохраняют требуемое GitHub расширение `.yml`.

## Issues

Доступны только две двуязычные формы: **Bug report** для воспроизводимой
ошибки и **Feature request** для ограниченного предложения. Свободные Issues
отключены. Формы не назначают labels или исполнителей, не добавляют Issue в
Project и не запускают workflow.

В поле области можно указать путь, навык, шаблон, профиль, генератор или
страницу документации. Не добавляйте секреты, персональные данные, приватные
пути или приватные логи.

## Releases

Полный SemVer-тег `vX.Y.Z`, включая prerelease и build metadata, обозначает
версию всего каталога. Push такого тега автоматически запускает Release
workflow; отдельного ручного запуска нет. Перед публикацией workflow отдельно
выполняет Compose `verify`, `tests` и активный `build`. Локальные build-артефакты
остаются в runner и не заменяют pinned Release assets.

GitHub Release содержит ZIP каталога `skills/`, manifest и `SHA256SUMS`.
Manifest перечисляет исходный commit, версии и контрольные суммы каждого
навыка. Workflow создаёт или продолжает draft Release, загружает assets и только
затем публикует его. Опубликованный Release не перезаписывается; используйте
GitHub Actions **Re-run** для продолжения draft того же тега.

Каждый из трёх assets получает GitHub provenance-attestation. После скачивания
проверяйте его вместе с источником workflow:

```powershell
gh attestation verify <asset-path> --repo simpleunion-space/AiSkills --signer-workflow simpleunion-space/AiSkills/.github/workflows/release.yaml
```
