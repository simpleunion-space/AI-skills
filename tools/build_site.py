"""Build a bilingual MkDocs site from the canonical AiSkills sources."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SKILLS_ROOT = PROJECT_ROOT / "src" / "skills"
DOCUMENTS_ROOT = PROJECT_ROOT / "docs"
CONFIG_TEMPLATE = PROJECT_ROOT / "tools" / "site" / "mkdocs.yaml"
REPOSITORY_URL = "https://github.com/simpleunion-space/AiSkills"


@dataclass(frozen=True)
class Skill:
    """The public catalog fields extracted from a canonical skill."""

    name: str
    description: str
    version: str
    root: Path


def build_site(output_dir: Path) -> None:
    """Strictly build a deployable static site into an empty output directory."""
    destination = output_dir.resolve()
    prepare_output_directory(destination)

    with tempfile.TemporaryDirectory(prefix="ai-skills-site-") as temporary_directory:
        temporary_root = Path(temporary_directory)
        docs_dir = temporary_root / "docs"
        docs_dir.mkdir()
        skills = collect_skills(SKILLS_ROOT)
        english_documents, russian_documents = copy_documentation(DOCUMENTS_ROOT, docs_dir)
        write_catalog_pages(docs_dir, skills)
        config_path = write_mkdocs_config(
            temporary_root,
            docs_dir,
            destination,
            skills,
            english_documents,
            russian_documents,
        )
        run_mkdocs(config_path)


def prepare_output_directory(destination: Path) -> None:
    """Create an output directory without overwriting an existing artifact."""
    if destination.exists() and any(destination.iterdir()):
        raise ValueError(f"Site output directory must be empty: {destination}")
    destination.mkdir(parents=True, exist_ok=True)


def collect_skills(skills_root: Path) -> list[Skill]:
    """Read catalog metadata from the sole tracked skill source."""
    skills: list[Skill] = []
    for skill_root in sorted(skills_root.iterdir(), key=lambda item: item.name):
        if not skill_root.is_dir() or skill_root.name.startswith("."):
            continue
        frontmatter = read_frontmatter(skill_root / "SKILL.md")
        metadata = frontmatter["metadata"]
        if not isinstance(metadata, Mapping):
            raise ValueError(f"Skill metadata must be a mapping: {skill_root}")
        name = frontmatter["name"]
        description = frontmatter["description"]
        version = metadata["version"]
        if not all(isinstance(value, str) for value in (name, description, version)):
            raise ValueError(f"Skill catalog fields must be strings: {skill_root}")
        skills.append(Skill(name, description, version, skill_root))
    return skills


def read_frontmatter(skill_file: Path) -> Mapping[str, object]:
    """Read the YAML mapping enclosed by a skill's frontmatter markers."""
    contents = skill_file.read_text(encoding="utf-8")
    if not contents.startswith("---\n"):
        raise ValueError(f"Skill frontmatter is missing: {skill_file}")
    closing_marker = contents.find("\n---\n", len("---\n"))
    if closing_marker == -1:
        raise ValueError(f"Skill frontmatter closing marker is missing: {skill_file}")
    parsed = yaml.safe_load(contents[len("---\n") : closing_marker])
    if not isinstance(parsed, Mapping):
        raise ValueError(f"Skill frontmatter must be a mapping: {skill_file}")
    return parsed


def copy_documentation(documents_root: Path, docs_dir: Path) -> tuple[list[Path], list[Path]]:
    """Copy existing English and Russian documents only into temporary sources."""
    english_documents: list[Path] = []
    russian_documents: list[Path] = []
    for source in sorted(documents_root.rglob("*.md")):
        relative_path = source.relative_to(documents_root)
        if source.name.endswith("_EN.md"):
            destination = docs_dir / "docs" / relative_path
            english_documents.append(relative_path)
        else:
            destination = docs_dir / "ru" / "docs" / relative_path
            russian_documents.append(relative_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    return english_documents, russian_documents


def write_catalog_pages(docs_dir: Path, skills: Iterable[Skill]) -> None:
    """Write bilingual catalog pages, linking every source item to GitHub."""
    skill_list = list(skills)
    write_text(
        docs_dir / "index.md",
        """# AiSkills

Portable [Agent Skills](https://agentskills.io/) for Codex and Claude Code.

[Русская версия](ru/index.md)

## Catalog

Browse the [skill catalog](skills/index.md) or read the
[installation guide](docs/installation_EN.md).
""",
    )
    write_text(
        docs_dir / "ru" / "index.md",
        """# AiSkills

Переносимые [Agent Skills](https://agentskills.io/) для Codex и Claude Code.

[English version](../index.md)

## Каталог

Откройте [каталог навыков](skills/index.md) или [инструкцию по подключению](docs/installation.md).
""",
    )
    write_text(docs_dir / "skills" / "index.md", render_catalog_index(skill_list, russian=False))
    write_text(
        docs_dir / "ru" / "skills" / "index.md",
        render_catalog_index(skill_list, russian=True),
    )
    for skill in skill_list:
        write_text(
            docs_dir / "skills" / f"{skill.name}.md",
            render_skill_page(skill, russian=False),
        )
        write_text(
            docs_dir / "ru" / "skills" / f"{skill.name}.md",
            render_skill_page(skill, russian=True),
        )


def render_catalog_index(skills: Iterable[Skill], *, russian: bool) -> str:
    """Render the compact catalog listing for one language."""
    title = "# Каталог навыков" if russian else "# Skill catalog"
    introduction = (
        (
            "Актуальные сведения читаются непосредственно из `src/skills`; "
            "копии исходников не хранятся."
        )
        if russian
        else "Entries are read directly from `src/skills`; no duplicate skill sources are stored."
    )
    lines = [title, "", introduction, ""]
    for skill in skills:
        lines.append(f"- [{skill.name}]({skill.name}.md) — {skill.description} (`{skill.version}`)")
    return "\n".join(lines) + "\n"


def render_skill_page(skill: Skill, *, russian: bool) -> str:
    """Render one catalog entry with installation and canonical-source links."""
    language_link = (
        f"[Русская версия](../ru/skills/{skill.name}.md)"
        if not russian
        else f"[English version](../../skills/{skill.name}.md)"
    )
    install_heading = "## Подключение" if russian else "## Install"
    install_text = (
        (
            "Скопируйте каталог навыка в `.agents/skills/` для Codex или в "
            "`.claude/skills/` для Claude Code."
        )
        if russian
        else (
            "Copy this skill directory to `.agents/skills/` for Codex or "
            "`.claude/skills/` for Claude Code."
        )
    )
    source_heading = "## Канонические материалы" if russian else "## Canonical materials"
    source_links = "\n".join(f"- [{label}]({url})" for label, url in canonical_links(skill))
    return "\n".join(
        (
            f"# {skill.name}",
            "",
            skill.description,
            "",
            language_link,
            "",
            "## Version",
            "",
            f"`{skill.version}`",
            "",
            install_heading,
            "",
            install_text,
            "",
            source_heading,
            "",
            source_links,
            "",
        ),
    )


def canonical_links(skill: Skill) -> list[tuple[str, str]]:
    """Return public GitHub links for every file in a skill source tree."""
    links: list[tuple[str, str]] = []
    for source in sorted(path for path in skill.root.rglob("*") if path.is_file()):
        relative_path = source.relative_to(PROJECT_ROOT).as_posix()
        links.append((source.relative_to(skill.root).as_posix(), source_url(relative_path)))
    return links


def source_url(relative_path: str) -> str:
    """Build a public source URL without losing characters in nested paths."""
    return f"{REPOSITORY_URL}/blob/master/{quote(relative_path, safe='/')}"


def write_mkdocs_config(
    temporary_root: Path,
    docs_dir: Path,
    site_dir: Path,
    skills: list[Skill],
    english_documents: list[Path],
    russian_documents: list[Path],
) -> Path:
    """Render dynamic navigation around the tracked Material configuration."""
    config = yaml.safe_load(CONFIG_TEMPLATE.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError(f"MkDocs configuration must be a mapping: {CONFIG_TEMPLATE}")
    config["docs_dir"] = str(docs_dir)
    config["site_dir"] = str(site_dir)
    config["nav"] = build_navigation(skills, english_documents, russian_documents)
    config_path = temporary_root / "mkdocs.yaml"
    write_text(config_path, yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
    return config_path


def build_navigation(
    skills: Iterable[Skill],
    english_documents: Iterable[Path],
    russian_documents: Iterable[Path],
) -> list[dict[str, object]]:
    """List every generated Markdown page so strict MkDocs builds stay warning-free."""
    english_skill_pages = [{skill.name: f"skills/{skill.name}.md"} for skill in skills]
    russian_skill_pages = [{skill.name: f"ru/skills/{skill.name}.md"} for skill in skills]
    english_doc_pages = [
        {document.stem.removesuffix("_EN"): f"docs/{document.as_posix()}"}
        for document in english_documents
    ]
    russian_doc_pages = [
        {document.stem: f"ru/docs/{document.as_posix()}"} for document in russian_documents
    ]
    return [
        {"Home": "index.md"},
        {"Skills": [{"Catalog": "skills/index.md"}, *english_skill_pages]},
        {"Documentation": english_doc_pages},
        {
            "Русский": [
                {"Главная": "ru/index.md"},
                {"Навыки": [{"Каталог": "ru/skills/index.md"}, *russian_skill_pages]},
                {"Документация": russian_doc_pages},
            ],
        },
    ]


def run_mkdocs(config_path: Path) -> None:
    """Build with warnings treated as errors, using the active Python environment."""
    try:
        subprocess.run(
            ["mkdocs", "build", "--strict", "--config-file", str(config_path)],
            check=True,
            cwd=PROJECT_ROOT,
        )
    except FileNotFoundError as error:
        raise RuntimeError(
            "MkDocs is unavailable; install the project's docs dependencies",
        ) from error


def write_text(path: Path, contents: str) -> None:
    """Write an UTF-8 generated source file and create its parent directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the explicit temporary artifact destination."""
    parser = argparse.ArgumentParser(description="Build the AiSkills Pages artifact.")
    parser.add_argument("--output-dir", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Build the site and return a conventional process status."""
    args = parse_args(argv)
    try:
        build_site(args.output_dir)
    except (OSError, RuntimeError, subprocess.CalledProcessError, ValueError) as error:
        print(f"Site build failed: {error}", file=sys.stderr)
        return 1
    print(f"Built Pages artifact: {args.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
