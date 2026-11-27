"""Verify the base contract and files specific to the ai-skills repository."""

import subprocess
import sys
from pathlib import Path

from tools.check_translations import validate_translation_hash
from tools.scripts import verify_template

CHANGELOG_TEMPLATE = "src/templates/skill/CHANGELOG.md.tmpl"
CHANGELOG_TEMPLATE_EN = "src/templates/skill/CHANGELOG_EN.md.tmpl"

PRODUCT_DIRECTORIES = (".github", ".gitverse", "src/skills", "src/templates/skill")
PRODUCT_FILES = (
    ".yamllint",
    ".gitverse/workflows/pages.yaml",
    "CHANGELOG.md",
    "CHANGELOG_EN.md",
    "pyproject.toml",
    "docs/issue-templates/Bug.md",
    "docs/issue-templates/Feature.md",
    "src/templates/skill/SKILL.md.tmpl",
    "src/templates/skill/SKILL.ru.md.tmpl",
    CHANGELOG_TEMPLATE,
    CHANGELOG_TEMPLATE_EN,
    "tools/docker/build.yaml",
    "tools/docker/compose.yaml",
    "tools/docker/requirements.lock",
    "tools/scripts/build.py",
    "tools/build_catalog.py",
    "tools/build_release.py",
    "tools/build_site.py",
    "tools/changelog.py",
    "tools/check_translations.py",
    "tools/release_pipeline.py",
    "tools/site/changelog_markup.py",
    "tools/site/localize.py",
    "tools/site/mkdocs.yaml",
    "tools/site/overrides/main.html",
    "tools/validate_skills.py",
)


def verify(root: Path) -> None:
    verify_template.verify(root)
    requirements = [
        {"path": path, "kind": kind, "status": "required"}
        for kind, paths in (("directory", PRODUCT_DIRECTORIES), ("file", PRODUCT_FILES))
        for path in paths
    ]
    verify_template.validate_requirements(root, requirements)
    if errors := validate_translation_hash(root / CHANGELOG_TEMPLATE, root / CHANGELOG_TEMPLATE_EN):
        raise ValueError("\n".join(errors))


def main() -> int:
    try:
        verify(Path.cwd())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print("Verified the base contract and ai-skills structure.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
