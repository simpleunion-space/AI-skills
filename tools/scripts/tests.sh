#!/usr/bin/env sh
set -eu

python -m tools.validate_skills src/skills
python -m tools.check_translations
python -m pytest -p no:cacheprovider
site_output=$(mktemp -d)
cleanup_site_output() {
    rm -rf "$site_output"
}
trap cleanup_site_output EXIT HUP INT TERM
python -m tools.build_site --output-dir "$site_output"
RUFF_CACHE_DIR=/tmp/ruff-cache ruff check .
RUFF_CACHE_DIR=/tmp/ruff-cache ruff format --check .

shell_files=$(find tools -type f -name '*.sh' -print)
if [ -n "$shell_files" ]; then
    printf '%s\n' "$shell_files" | xargs shellcheck -x
fi

yaml_files=$(find .github tools src -type f \( -name '*.yaml' -o -name '*.yml' \) -print)
if [ -n "$yaml_files" ]; then
    printf '%s\n' "$yaml_files" | xargs yamllint -c .yamllint
fi
