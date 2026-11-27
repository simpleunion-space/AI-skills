# Настройка площадок

Все три репозитория независимы. У каждого свой SSH remote. Ветка `master`
локальной рабочей копии отслеживает `github/master`.

| Remote | SSH-адрес |
| --- | --- |
| `github` | `git@github.com:simpleunion-space/ai-skills.git` |
| `gitverse` | `git@gitverse.ru:simpleunion-space/ai-skills.git` |
| `gitflic` | `git@gitflic.ru:simpleunion-space/ai-skills.git` |

## Шаблоны

| Площадка | Баг и фича | Запрос на слияние |
| --- | --- | --- |
| GitHub | Выберите форму Bug report или Feature request при создании Issue. | GitHub подставляет `.github/PULL_REQUEST_TEMPLATE.md`. |
| GitVerse | Скопируйте Markdown [бага](https://gitverse.ru/simpleunion-space/ai-skills/raw/master/docs/issue-templates/Bug.md) или [фичи](https://gitverse.ru/simpleunion-space/ai-skills/raw/master/docs/issue-templates/Feature.md) в описание. | Скопируйте [Markdown запроса на слияние](https://gitverse.ru/simpleunion-space/ai-skills/raw/master/.github/PULL_REQUEST_TEMPLATE.md). |
| GitFlic | Скопируйте Markdown [бага](https://github.com/simpleunion-space/ai-skills/raw/master/docs/issue-templates/Bug.md) или [фичи](https://github.com/simpleunion-space/ai-skills/raw/master/docs/issue-templates/Feature.md) в описание проблемы. | В настройках запросов на слияние вставьте [Markdown запроса на слияние](https://github.com/simpleunion-space/ai-skills/raw/master/.github/PULL_REQUEST_TEMPLATE.md) в поле **Шаблон описания**. [Документация GitFlic](https://docs.gitflic.ru/latest/project/merge_settings/) |

Те же Markdown-файлы доступны в локальной копии репозитория в
`docs/issue-templates/` и `.github/PULL_REQUEST_TEMPLATE.md`.

## Публикация сайта

- **GitHub.** Владелец проверяет точное имя репозитория `ai-skills`, отключает
  Wiki и в Settings → Pages выбирает источник **GitHub Actions**.
  Сайт публикуется на [GitHub Pages](https://simpleunion-space.github.io/ai-skills/).
  [Сборка и релизы на GitHub](github.md)
- **GitVerse.** В публичном репозитории включите CI/CD. В Настройки → Страницы
  включите Pages и выберите источник **Воркфлоу**. Сайт публикуется на
  [GitVerse Pages](https://simpleunion-space.gitverse.site/ai-skills/).
  На вкладке CI/CD проверьте запуск `Deploy GitVerse Pages` из
  `.gitverse/workflows/pages.yaml` ветки `master`.
  [Публикация из workflow](https://gitverse.ru/docs/pages/docs/from-workflow)
- **GitFlic.** Для полного сайта MkDocs требуется нативный хостинг статического
  HTML. Публикация отложена до его появления. [Документация GitFlic](https://docs.gitflic.ru/latest/)

Оба Pages workflow собирают сайт MkDocs из своей ветки `master`. Сборку
запускает push в `master` или ручной запуск из этой ветки. После первого
развёртывания откройте главную и вложенную страницу навыка в браузере.
Проверьте версию навыка, загрузку ресурсов, переключение RU/EN на
соответствующую страницу, поиск по русским словоформам, ссылки на исходники
навыка и скачивание шаблонов.

На GitVerse проверьте заголовок и содержимое главной страницы. Площадка
может вернуть страницу «Страница не найдена» с HTTP-статусом 200.

В Markdown под `docs/` можно ссылаться относительными путями на изображения
AVIF, GIF, ICO, JPEG, PNG и WebP, а также на вложения PDF, TXT и ZIP из того же
дерева. В каждой языковой версии публикуются вложения, на которые ведут
ссылки её страниц. Храните документы и вложения обычными файлами с
переносимыми именами. Битые ссылки на файлы и якоря, а также совпадающие
маршруты останавливают сборку. Сайт использует системные шрифты.
[Настройка сборщика](https://github.com/simpleunion-space/ai-skills/blob/master/tools/site/mkdocs.yaml)

## Переход с Material for MkDocs

Критическая поддержка Material заканчивается 5 мая 2027 года. Основной кандидат
на замену — Zensical. Он читает конфигурацию MkDocs, но пока не поддерживает
`hooks`. Текущие хуки задают язык HTML, соответствие страниц RU/EN, адреса
переключателя и список публикуемых вложений. Эти функции нужно перенести в
подготовку страниц или поддерживаемый шаблон.
[Срок поддержки Material](https://zensical.org/upcoming-changes/)
· [Руководство по переходу](https://zensical.org/docs/compatibility/mkdocs/migration/)

До окончания поддержки соберите обе версии сайта параллельно в отдельные
каталоги для GitHub и GitVerse. Сравните публичные пути и канонические URL,
язык HTML, `hreflang`, переключатель, русский поиск, журналы и ссылки на
исходники. Проверьте, что ошибки внутренних ссылок по-прежнему останавливают
сборку. Переходите после прохождения этого набора проверок в Compose и
проверки предпросмотра под `/ai-skills/`.
