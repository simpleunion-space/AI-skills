<!-- source-sha256: 0e5548f6692124157876b35bbb8afcb4c3fbffe70b17c1134bcd4480d79fb15f -->

# Development

All checks run through Docker Compose on Windows, Linux, and macOS. The
container includes Python 3.12, project dependencies, and linters; do not run
checks through Python on the host.

| Action | Command | Side effects |
| --- | --- | --- |
| Verify | `docker compose -f tools/docker/verify.yaml run --rm verify` | Local Docker image and cache; checks the complete base contract, source is read-only |
| Test | `docker compose -f tools/docker/tests.yaml run --rm tests` | Local Docker image and cache; validators, tests, and linters, source is read-only |
| Build | `docker compose -f tools/docker/build.yaml run --rm build` | Local Docker image and cache; replaces only `build/catalog` and `build/site` |
| Workspace | `docker compose -f tools/docker/compose.yaml up -d workspace` | Starts an interactive workspace with the working tree for explicit local work |

The public `verify` first runs internal `verify-template.sh`, which checks the
base contract, unresolved template tokens, and Git diff whitespace. `verify`
then checks AiSkills structure, configuration, and tools.
`verify-template.sh` is not a standalone user command. `tests` validates skills
and translations and runs pytest, a strict MkDocs build, Ruff, ShellCheck, and
yamllint. `build` validates skills and translations again, then builds local
`build/catalog` and `build/site` without reading Git state. These are two
independent artifacts with different consumers: `catalog` is a deterministic,
machine-readable snapshot of the skill catalog (a ZIP of the `src/skills/`
tree, a content-hash manifest, and `SHA256SUMS`); the version rebuilt from a
tag-pinned commit gets attached to a GitHub Release and is consumed
programmatically -- for example, the `create-repository` skill clones the
template repository specifically for content that mirrors this catalog.
`site` is an ordinary human-readable documentation website from `docs/`,
built by MkDocs and published to GitHub Pages; it is not a GitHub Release and
is not meant for programmatic consumption.

On Linux and macOS, `make -f make/Makefile verify`, `build`, `tests`, `up`, and
`down` are facades over the same Compose commands. On Windows, use the Compose
commands directly. No secrets are required. If a future skill calls an external
service, document its environment variables and safe rollback in that skill.
