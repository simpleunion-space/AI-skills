<!-- source-sha256: 52620d08c753a9066e675daf1999d7f954bc616fbf1f1b9895bb428c38489d48 -->

# AiSkills

This repository contains portable skills for AI agents. The canonical skill
sources live in `src/skills`; they follow the Agent Skills standard and can be
connected to Codex and Claude Code without duplicating content.

[![Pages](https://img.shields.io/badge/site-GitHub%20Pages-222222?logo=github)](https://simpleunion-space.github.io/AiSkills/)
[![Release](https://img.shields.io/github/v/release/simpleunion-space/AiSkills)](https://github.com/simpleunion-space/AiSkills/releases)

## Structure

- `src/skills` contains completed skills.
- `src/templates` contains templates and reference material for skill authors.
- `make` is a Docker Compose facade for Linux and macOS.
- `tools` contains local structure and translation validators.
- `tools/scripts` contains internal verification and build scripts run in containers.
- `tools/docker` contains Docker Compose entry points for checks, builds, and a workspace.
- `tests` contains automated checks and fixtures.
- `docs` contains detailed documentation.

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

The first run builds a local image and Docker cache; containers mount the
source tree read-only for checks. `build` writes only `build/catalog` and
`build/site`: a local skill ZIP, manifest, `SHA256SUMS`, and static site. It is
a snapshot of the actual working tree, not a GitHub Release. On Linux and
macOS, the same operations are available through `make -f make/Makefile
verify`, `tests`, `build`, `up`, and `down`.

The public `verify` first runs the internal base preflight in
`tools/scripts/verify-template.sh`, then checks the AiSkills structure and
tools. `verify-template.sh` is not a standalone user command.

## Connecting a skill

Copy the required `src/skills/<skill-name>` directory to `.agents/skills/` in a
working repository for Codex, or to `.claude/skills/` for Claude Code. See the
[installation guide](docs/installation_EN.md) for details.

Russian documentation is the source of truth. Whenever it changes, update its
English `_EN` counterpart in the same task.

## GitHub

The public catalog is available through
[GitHub Pages](https://simpleunion-space.github.io/AiSkills/). Catalog versions,
ready-to-use archives, and provenance attestations are published through
[GitHub Releases](https://github.com/simpleunion-space/AiSkills/releases).
Feedback is available only through structured
[Issue Forms](https://github.com/simpleunion-space/AiSkills/issues/new/choose):
bug reports and feature requests. Blank Issues and automatic routing are
disabled.
