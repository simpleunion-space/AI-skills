<!-- source-sha256: 99381fab6f2ebc790fa38ff24de149d021ede03e77f48b2c418f907ede07a877 -->

# ai-skills

This repository contains portable skills for AI agents. The canonical skill
sources live in `src/skills`; they follow the Agent Skills standard and can be
connected to Codex and Claude Code without duplicating content.

[GitHub Pages](https://simpleunion-space.github.io/ai-skills/) ·
[GitHub Releases](https://github.com/simpleunion-space/ai-skills/releases)

## Structure

- `src/skills` contains completed skills.
- `src/templates` contains templates and reference material for skill authors.
- `make` is a Docker Compose facade for Linux and macOS.
- `tools` contains local structure and translation validators.
- `tools/scripts` contains internal verification and build scripts run in containers.
- `tools/docker` contains Docker Compose entry points for checks, builds, and a workspace.
- `tests` contains automated checks and fixtures.
- `docs` contains detailed documentation.
- [CHANGELOG_EN.md](CHANGELOG_EN.md) tracks catalog versions. Each skill has
  its own version and a pair of changelogs, `CHANGELOG.md` and `CHANGELOG_EN.md`.

## Checks

All checks require Docker Engine with Docker Compose. The container includes
Python 3.12 and the development dependencies, so checks do not need to run
through Python on the host.

Use the same commands on Windows, Linux, and macOS:

```powershell
docker compose -f tools/docker/verify.yaml run --rm verify
docker compose -f tools/docker/tests.yaml run --rm tests
docker compose -f tools/docker/build.yaml run --rm build
```

Compose builds the image before each run and reuses the Docker build cache.
Check containers mount the source tree read-only. `build` produces
`build/catalog` and `build/site` from one working-tree snapshot, including
the local skill ZIP, manifest, `SHA256SUMS`, and static site. On Linux and
macOS, GNU Make and Python 3 on the host enable the `verify`, `tests`,
`build`, `up`, and `down` targets through `make -f make/Makefile`.

The public `verify` checks the `base` contract in `templates.json`, then
checks the ai-skills structure and tools. See the [development guide](docs/development_EN.md)
for template updates.

## Connecting a skill

Copy the required `src/skills/<skill-name>` directory to `.agents/skills/` in a
working repository for Codex, or to `.claude/skills/` for Claude Code. See the
[installation guide](docs/installation_EN.md) for details.

The first skill, [create-repository](src/skills/create-repository/SKILL.md), creates
projects from the `repo-templates` GitHub tag `v1.0.6`. Generation requires
Git and Python 3.12.

Russian documentation is the source of truth. Whenever it changes, update its
English `_EN` counterpart in the same task.

Record changes under the applicable SemVer version. Skill versions evolve
independently of the catalog tag.

## Hosting

[GitHub](https://github.com/simpleunion-space/ai-skills) ·
[GitVerse](https://gitverse.ru/simpleunion-space/ai-skills) ·
[GitFlic](https://gitflic.ru/project/simpleunion-space/ai-skills)

The catalog site is published on [GitHub Pages](https://simpleunion-space.github.io/ai-skills/)
and [GitVerse Pages](https://simpleunion-space.gitverse.site/ai-skills/).
Catalog archives and attestations are published in
[GitHub Releases](https://github.com/simpleunion-space/ai-skills/releases).

[Bug](docs/issue-templates/Bug.md) · [Feature](docs/issue-templates/Feature.md) ·
[Merge request](.github/PULL_REQUEST_TEMPLATE.md) ·
[GitHub Issue Forms](https://github.com/simpleunion-space/ai-skills/issues/new/choose)

See the [hosting guide](docs/hosting_EN.md) for publishing and template setup.
