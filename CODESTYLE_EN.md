<!-- source-sha256: 5c1ed463b10d6a7d9edd62b1358f1c8e4d9459e2d00ae87dd4b96ca458ad603d -->

# Code Style

Formatting is defined by `.editorconfig` and `pyproject.toml`. Use UTF-8, LF,
a final newline, and space indentation. Markdown documents preserve meaningful
trailing whitespace.

Python code must support Python 3.12, be formatted with Ruff, and pass `ruff
check`. Write shell scripts for POSIX `sh` with `set -eu` and check them with
ShellCheck; check YAML with yamllint. The public `verify` first checks the base
contract through internal `verify-template.sh`, then the AiSkills contract. The
`tests` container runs tests and linters; the `build` container creates local
artifacts. Artifacts in `build/` are generated and are not edited by hand.

Regular YAML files use the `.yaml` extension. GitHub Issue Forms remain `.yml`,
and Jekyll uses the `_config.yml` root configuration as exceptions.

Write `SKILL.md` in concise, imperative English. Move detail to `references/`;
use paths relative to the skill root. Generated, vendor, and third-party
material is not edited by hand.

A behavior change requires tests and both language versions of documentation to
be updated.
