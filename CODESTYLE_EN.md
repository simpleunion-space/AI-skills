<!-- source-sha256: 33d315ca6ad16a4d33cd13969dfe1fb47643b14d5b6ce6b9003c5ec7d2982144 -->

# Code Style

Formatting is defined by `.editorconfig` and `pyproject.toml`. Use UTF-8, LF,
a final newline, and space indentation. Markdown documents preserve meaningful
trailing whitespace.

Python code must support Python 3.12, be formatted with Ruff, and pass `ruff
check`. Check YAML with yamllint. The public `verify` first checks the base
contract through internal `verify_template.py`, then the ai-skills contract. The
`tests` container runs tests and linters; the `build` container creates local
artifacts. Artifacts in `build/` are generated and are not edited by hand.

Regular YAML files use the `.yaml` extension. GitHub Issue Forms retain `.yml`.

Write `SKILL.md` in concise, imperative English. Move detail to `references/`;
use paths relative to the skill root. Generated, vendor, and third-party
material is not edited by hand.

A behavior change requires tests and both language versions of documentation to
be updated.

The template updater manages `make/common.mk` and `tools/scripts/run_compose.py`.
Reconcile changes to these files with the selected base template release.
