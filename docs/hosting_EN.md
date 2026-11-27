<!-- source-sha256: ecaad88085326c0679c2d32f720057a3a8d031267b33c1564a3b381325cfc58a -->

# Hosting setup

The three repositories are independent. Each has its own SSH remote. The
local `master` branch tracks `github/master`.

| Remote | SSH URL |
| --- | --- |
| `github` | `git@github.com:simpleunion-space/ai-skills.git` |
| `gitverse` | `git@gitverse.ru:simpleunion-space/ai-skills.git` |
| `gitflic` | `git@gitflic.ru:simpleunion-space/ai-skills.git` |

## Templates

| Platform | Bug and feature | Merge request |
| --- | --- | --- |
| GitHub | Select Bug report or Feature request when opening an issue. | GitHub fills in `.github/PULL_REQUEST_TEMPLATE.md`. |
| GitVerse | Copy the [bug](https://gitverse.ru/simpleunion-space/ai-skills/raw/master/docs/issue-templates/Bug.md) or [feature](https://gitverse.ru/simpleunion-space/ai-skills/raw/master/docs/issue-templates/Feature.md) Markdown into the description. | Copy the [merge request Markdown](https://gitverse.ru/simpleunion-space/ai-skills/raw/master/.github/PULL_REQUEST_TEMPLATE.md). |
| GitFlic | Copy the [bug](https://github.com/simpleunion-space/ai-skills/raw/master/docs/issue-templates/Bug.md) or [feature](https://github.com/simpleunion-space/ai-skills/raw/master/docs/issue-templates/Feature.md) Markdown into the issue description. | In merge request settings, paste the [merge request Markdown](https://github.com/simpleunion-space/ai-skills/raw/master/.github/PULL_REQUEST_TEMPLATE.md) into **Description template**. [GitFlic documentation](https://docs.gitflic.ru/latest/project/merge_settings/) |

The same Markdown files are available in a local checkout under
`docs/issue-templates/` and `.github/PULL_REQUEST_TEMPLATE.md`.

## Website publishing

- **GitHub.** The owner checks that the repository name is exactly `ai-skills`,
  disables Wiki, and selects **GitHub Actions** in Settings → Pages.
  The site is published at [GitHub Pages](https://simpleunion-space.github.io/ai-skills/).
  [GitHub builds and releases](github_EN.md)
- **GitVerse.** Enable CI/CD in the public repository. In Settings → Pages,
  enable Pages and select **Workflow** as the source. The site is published at
  [GitVerse Pages](https://simpleunion-space.gitverse.site/ai-skills/).
  On the CI/CD tab, check that `Deploy GitVerse Pages` runs from
  `.gitverse/workflows/pages.yaml` on `master`.
  [Publishing from a workflow](https://gitverse.ru/docs/pages/docs/from-workflow)
- **GitFlic.** The full MkDocs site requires native static HTML hosting.
  Publishing is deferred until that service is available. [GitFlic documentation](https://docs.gitflic.ru/latest/)

Each Pages workflow builds the MkDocs site from its own `master` branch. A push
to `master` or a manual run from that branch starts the build. After the first
deployment, open the home page and a nested skill page in a browser. Check the
skill version, asset loading, the language switch to the corresponding page,
search for Russian word forms, skill source links, and template downloads.

On GitVerse, check the page title and home page content. The platform may
serve a “Page not found” page with an HTTP 200 status.

Markdown under `docs/` can use relative links to AVIF, GIF, ICO, JPEG, PNG, and
WebP images or PDF, TXT, and ZIP attachments from the same tree. Each language
site publishes the attachments linked by its pages. Keep documents and
attachments as regular files with portable names. Broken file or anchor
links and conflicting routes stop the build. The site uses system fonts.
[Build configuration](https://github.com/simpleunion-space/ai-skills/blob/master/tools/site/mkdocs.yaml)

## Material for MkDocs migration

Critical maintenance for Material ends May 5, 2027. Zensical is the leading
candidate. It reads MkDocs configuration, but does not yet support `hooks`.
The current hooks set the HTML language, pair RU/EN pages, supply switcher
URLs, and select published attachments. Move these responsibilities into
page generation or a supported template.
[Material support timeline](https://zensical.org/upcoming-changes/)
· [Migration guide](https://zensical.org/docs/compatibility/mkdocs/migration/)

Before maintenance ends, build both sites side by side into separate directories
for GitHub and GitVerse. Compare public paths, canonical URLs, HTML language,
`hreflang`, the language switch, Russian search, changelogs, and source links.
Check that broken internal links still fail the build. Switch after this
checklist passes in Compose and in a preview under `/ai-skills/`.
