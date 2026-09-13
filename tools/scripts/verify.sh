#!/usr/bin/env sh
set -eu

sh tools/scripts/verify-template.sh

for directory in .github .github/workflows docs src/skills src/templates src/templates/skill; do
    if [ ! -d "$directory" ]; then
        printf 'Required AiSkills directory is missing: %s\n' "$directory" >&2
        exit 1
    fi
done

for file in .dockerignore .yamllint pyproject.toml tools/__init__.py \
    tools/validate_skills.py tools/check_translations.py tools/build_catalog.py \
    tools/build_release.py tools/build_site.py; do
    if [ ! -f "$file" ]; then
        printf 'Required AiSkills file is missing: %s\n' "$file" >&2
        exit 1
    fi
done
