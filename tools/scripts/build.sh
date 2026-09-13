#!/usr/bin/env sh
set -eu

temporary_root=$(mktemp -d)
cleanup() {
    rm -rf "$temporary_root"
}
trap cleanup EXIT HUP INT TERM

python -m tools.validate_skills src/skills
python -m tools.check_translations
python -m tools.build_catalog --catalog src/skills --output-dir "$temporary_root/catalog"
python -m tools.build_site --output-dir "$temporary_root/site"

mkdir -p build
rm -rf build/catalog build/site
mv "$temporary_root/catalog" build/catalog
mv "$temporary_root/site" build/site

printf '%s\n' 'Built local catalog and Pages artifacts in build/.'
