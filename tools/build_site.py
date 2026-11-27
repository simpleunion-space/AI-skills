"""Build a bilingual MkDocs site from the canonical ai-skills sources."""

from __future__ import annotations

import argparse
import shutil
import string
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import quote

import yaml

from tools.changelog import read_changelogs
from tools.check_translations import (
    BILINGUAL_ISSUE_TEMPLATES,
    scan_documentation,
    validate_translations,
)
from tools.site.changelog_markup import render_skill_changelog
from tools.validate_skills import Skill, load_catalog, validate_path_component

CONFIG_TEMPLATE = Path(__file__).resolve().with_name("site") / "mkdocs.yaml"
STATIC_SUFFIXES = {
    ".avif",
    ".gif",
    ".ico",
    ".jpeg",
    ".jpg",
    ".pdf",
    ".png",
    ".txt",
    ".webp",
    ".zip",
}
REPOSITORY_NAME = "simpleunion-space/ai-skills"
PUNCTUATION_ESCAPE = str.maketrans(
    {character: f"&#{ord(character)};" for character in string.punctuation},
)


@dataclass(frozen=True)
class SitePlatform:
    """Public URLs for one hosting platform."""

    site_url: str
    repository_url: str
    source_prefix: str

    def file_url(self, path: PurePosixPath, *, raw: bool = False) -> str:
        prefix = "raw/master" if raw else self.source_prefix
        return f"{self.repository_url}/{prefix}/{quote(path.as_posix(), safe='/')}"


PLATFORMS = {
    "github": SitePlatform(
        "https://simpleunion-space.github.io/ai-skills/",
        f"https://github.com/{REPOSITORY_NAME}",
        "blob/master",
    ),
    "gitverse": SitePlatform(
        "https://simpleunion-space.gitverse.site/ai-skills/",
        f"https://gitverse.ru/{REPOSITORY_NAME}",
        "content/master",
    ),
}


def build_site(
    output_dir: Path, *, platform: str = "github", source_root: Path | None = None
) -> None:
    """Strictly build a deployable static site into an empty output directory."""
    hosting = PLATFORMS[platform]
    destination = output_dir.resolve()
    root = Path.cwd() if source_root is None else source_root.resolve()
    errors: list[str] = []
    inventory = scan_documentation(root, errors)
    errors.extend(validate_translations(root, inventory=inventory))
    if errors:
        raise ValueError("Invalid translations:\n" + "\n".join(errors))
    read_changelogs(root)
    skills = load_catalog(root / "src" / "skills")
    prepare_output_directory(destination)

    with tempfile.TemporaryDirectory(
        prefix=".ai-skills-site-",
        dir=destination.parent,
    ) as temporary_directory:
        temporary_root = Path(temporary_directory)
        docs_dir = temporary_root / "docs"
        docs_dir.mkdir()
        english_documents, russian_documents = copy_documentation(root, inventory, docs_dir)
        shutil.copyfile(root / "CHANGELOG_EN.md", docs_dir / "CHANGELOG_EN.md")
        shutil.copyfile(root / "CHANGELOG.md", docs_dir / "ru" / "CHANGELOG.md")
        write_catalog_pages(docs_dir, skills, hosting)
        config_path = write_mkdocs_config(
            temporary_root,
            docs_dir,
            destination,
            skills,
            english_documents,
            russian_documents,
            hosting,
        )
        run_mkdocs(config_path)
    index_pages = ("index.html", "skills/index.html", "ru/index.html", "ru/skills/index.html")
    for relative_path in index_pages:
        page = destination / relative_path
        if not page.is_file() or not page.stat().st_size:
            raise RuntimeError(f"MkDocs did not produce the expected page: {page}")


def prepare_output_directory(destination: Path) -> None:
    """Create an output directory without overwriting an existing artifact."""
    if destination.exists() and any(destination.iterdir()):
        raise ValueError(f"Site output directory must be empty: {destination}")
    destination.mkdir(parents=True, exist_ok=True)


def copy_documentation(
    source_root: Path, inventory: Iterable[Path], docs_dir: Path
) -> tuple[list[Path], list[Path]]:
    """Stage documents and eligible attachments for MkDocs link resolution."""
    english_documents: list[Path] = []
    russian_documents: list[Path] = []
    documents_root = source_root / "docs"
    for source in inventory:
        if not source.is_relative_to(documents_root):
            continue
        relative_path = source.relative_to(documents_root)
        if not publishable_path(relative_path):
            continue
        if source.suffix.lower() in STATIC_SUFFIXES:
            for site_directory in ("docs", "ru/docs"):
                destination = docs_dir / site_directory / relative_path
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
            continue
        if source.suffix != ".md":
            continue
        if Path("docs") / relative_path in BILINGUAL_ISSUE_TEMPLATES:
            targets = (("docs", english_documents), ("ru/docs", russian_documents))
        elif source.name.endswith("_EN.md"):
            targets = (("docs", english_documents),)
        else:
            targets = (("ru/docs", russian_documents),)
        for site_directory, documents in targets:
            destination = docs_dir / site_directory / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            documents.append(relative_path)
    return english_documents, russian_documents


def publishable_path(relative_path: Path) -> bool:
    """Keep local state and nonportable paths out of the Pages input tree."""
    for part in relative_path.parts:
        if part.startswith("."):
            return False
        try:
            validate_path_component(part)
        except ValueError:
            return False
        if Path(part).suffix.casefold() in {".key", ".pem", ".p12", ".pfx"}:
            return False
    return True


def validate_page_routes(docs_dir: Path, site_dir: Path, *, directory_urls: bool) -> None:
    """Check all staged Markdown routes before MkDocs resolves overlapping pages."""
    from mkdocs.structure.files import File

    from tools.site.attachments import validate_routes

    validate_routes(
        File(path.relative_to(docs_dir).as_posix(), str(docs_dir), str(site_dir), directory_urls)
        for path in sorted(docs_dir.rglob("*.md"))
    )


def write_catalog_pages(docs_dir: Path, skills: Iterable[Skill], hosting: SitePlatform) -> None:
    """Write bilingual catalog pages with links to the platform's repository."""
    skill_list = list(skills)
    write_text(
        docs_dir / "index.md",
        """# ai-skills

Portable [Agent Skills](https://agentskills.io/) for Codex and Claude Code.

## Catalog

Browse the [skill catalog](skills/index.md) or read the
[installation guide](docs/installation_EN.md).

See the [catalog changelog](CHANGELOG_EN.md).
""",
    )
    write_text(
        docs_dir / "ru" / "index.md",
        """# ai-skills

Переносимые [Agent Skills](https://agentskills.io/) для Codex и Claude Code.

## Каталог

Откройте [каталог навыков](skills/index.md) или [инструкцию по подключению](docs/installation.md).

См. [историю изменений каталога](CHANGELOG.md).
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
            render_skill_page(skill, hosting, russian=False),
        )
        write_text(
            docs_dir / "ru" / "skills" / f"{skill.name}.md",
            render_skill_page(skill, hosting, russian=True),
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
        description = render_description(skill.description, russian=russian)
        lines.append(f"- [{skill.name}]({skill.name}.md) — {description} (`{skill.version}`)")
    return "\n".join(lines) + "\n"


def markdown_text(value: str) -> str:
    """Render a plain-text field without activating its Markdown or HTML."""
    return " ".join(value.split()).translate(PUNCTUATION_ESCAPE)


def render_description(value: str, *, russian: bool) -> str:
    """Mark the language of the English description on Russian pages."""
    description = markdown_text(value)
    return f'<span lang="en">{description}</span>' if russian else description


def render_skill_page(skill: Skill, hosting: SitePlatform, *, russian: bool) -> str:
    """Render one catalog entry with installation and canonical-source links."""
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
    changelog_heading = "## История изменений" if russian else "## Changelog"
    version_heading = "## Версия" if russian else "## Version"
    links = canonical_links(skill, hosting)
    source_links = "\n".join(f"- [{markdown_text(label)}]({url})" for label, url in links)
    filename = "CHANGELOG.md" if russian else "CHANGELOG_EN.md"
    path_prefix = PurePosixPath("src", "skills", skill.name)
    changelog = render_skill_changelog(
        skill.root / filename,
        lambda path, raw: hosting.file_url(path_prefix / path, raw=raw),
    )
    return "\n".join(
        (
            f"# {skill.name}",
            "",
            render_description(skill.description, russian=russian),
            "",
            version_heading,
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
            changelog_heading,
            "",
            changelog,
            "",
        ),
    )


def canonical_links(skill: Skill, hosting: SitePlatform) -> list[tuple[str, str]]:
    """Return public links for every file in a skill source tree."""
    links: list[tuple[str, str]] = []
    for source in skill.files:
        relative_to_skill = source.relative_to(skill.root)
        relative_path = PurePosixPath("src", "skills", skill.name, relative_to_skill.as_posix())
        url = hosting.file_url(relative_path)
        links.append((relative_to_skill.as_posix(), url))
    return links


def write_mkdocs_config(
    temporary_root: Path,
    docs_dir: Path,
    site_dir: Path,
    skills: list[Skill],
    english_documents: list[Path],
    russian_documents: list[Path],
    hosting: SitePlatform,
) -> Path:
    """Render dynamic navigation around the tracked Material configuration."""
    config = yaml.safe_load(CONFIG_TEMPLATE.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError(f"MkDocs configuration must be a mapping: {CONFIG_TEMPLATE}")
    validate_page_routes(docs_dir, site_dir, directory_urls=config.get("use_directory_urls", True))
    config["docs_dir"] = str(docs_dir)
    config["site_dir"] = str(site_dir)
    config["site_url"] = hosting.site_url
    config["repo_url"] = hosting.repository_url
    config["repo_name"] = REPOSITORY_NAME
    config["hooks"] = [
        str(CONFIG_TEMPLATE.with_name(hook)) for hook in ("localize.py", "attachments.py")
    ]
    config["theme"]["custom_dir"] = str(CONFIG_TEMPLATE.with_name("overrides"))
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
        {"Changelog": "CHANGELOG_EN.md"},
        {"Documentation": english_doc_pages},
        {
            "Русский": [
                {"Главная": "ru/index.md"},
                {"Навыки": [{"Каталог": "ru/skills/index.md"}, *russian_skill_pages]},
                {"История изменений": "ru/CHANGELOG.md"},
                {"Документация": russian_doc_pages},
            ],
        },
    ]


def run_mkdocs(config_path: Path) -> None:
    """Build with warnings treated as errors, using the active Python environment."""
    subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "--strict", "--config-file", str(config_path)],
        check=True,
    )


def write_text(path: Path, contents: str) -> None:
    """Write an UTF-8 generated source file and create its parent directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the explicit temporary artifact destination."""
    parser = argparse.ArgumentParser(description="Build the ai-skills Pages artifact.")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--platform", choices=PLATFORMS, default="github")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Build the site and return a conventional process status."""
    args = parse_args(argv)
    try:
        build_site(args.output_dir, platform=args.platform)
    except (OSError, RuntimeError, subprocess.CalledProcessError, ValueError) as error:
        print(f"Site build failed: {error}", file=sys.stderr)
        return 1
    print(f"Built Pages artifact: {args.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
