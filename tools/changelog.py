"""Validate catalog changelogs and render release notes from a verified version delta."""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from tools.check_translations import validate_translation_hash
from tools.release_contract import SEMVER_PATTERN, require_release_tag, semver_precedence

SKILL_CHANGE_HEADINGS = {
    "ru": {"Добавлено": "Added", "Изменено": "Changed", "Удалено": "Removed"},
    "en": {heading: heading for heading in ("Added", "Changed", "Removed")},
}
REPOSITORY_HEADINGS = {"ru": "Изменения репозитория", "en": "Repository"}
SKILL_NAME = r"[a-z0-9]+(?:-[a-z0-9]+)*"
RECORD = re.compile(r"- \x60(" + SKILL_NAME + r")\x60 \x60([^\x60]+)\x60(?: → \x60([^\x60]+)\x60)?")
FENCE = re.compile(r"[ \t]*(\x60{3,}|~{3,})(.*)")
HEADING = re.compile(r" {0,3}(#{2,3})(?:[ \t]+(.*)|$)")
MARKUP = re.compile(
    r"(?<!\\)(?:<!--|</?(?:h[1-6]|li)(?=[\s/>]))"
    r"|(?<!\x60)(\x60+)(?!\x60).*?(?<!\x60)\1(?!\x60)",
    re.I,
)


@dataclass
class CatalogChanges:
    added: dict[str, str] = field(default_factory=dict)
    changed: dict[str, tuple[str, str]] = field(default_factory=dict)
    removed: dict[str, str] = field(default_factory=dict)


@dataclass
class ChangelogSection:
    changes: CatalogChanges = field(default_factory=CatalogChanges)
    lines: list[str] = field(default_factory=list)


def visible_line(line: str, in_comment: bool, location: str) -> tuple[str, bool]:
    """Keep Markdown source outside HTML comments and recognize literal code spans."""
    parts = []
    start = 0
    while start < len(line):
        if in_comment:
            end = line.find("-->", start)
            if end < 0:
                break
            start = end + 3
            in_comment = False
            continue
        token = MARKUP.search(line, start)
        if token is None:
            parts.append(line[start:])
            break
        parts.append(line[start : token.start()])
        if token[1]:
            parts.append(token[0])
        elif token[0] == "<!--":
            in_comment = True
        else:
            raise ValueError(f"{location}: use Markdown headings and entries instead of raw HTML")
        start = token.end()
    return "".join(parts), in_comment


def changelog_lines(source: str, path: Path) -> Iterator[tuple[int, str, bool]]:
    """Distinguish plain Markdown from fenced examples and strip comments."""
    fence: str | None = None
    in_comment = False
    for number, line in enumerate(source.splitlines(), start=1):
        location = f"{path}:{number}"
        marker = FENCE.fullmatch(line)
        if marker and "\x60" in marker[1] and "\x60" in marker[2]:
            marker = None
        if fence is not None:
            yield number, line, True
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
        elif not in_comment and marker:
            fence = marker[1]
            yield number, line, True
        else:
            line, in_comment = visible_line(line, in_comment, location)
            yield number, line, False
    if fence is not None:
        raise ValueError(f"{path}: unclosed Markdown fence in changelog")
    if in_comment:
        raise ValueError(f"{path}: unclosed HTML comment in changelog")


def parse_changelog(path: Path, language: str) -> dict[str, ChangelogSection]:
    """Read the exact version headings and structured skill change records."""
    headings = SKILL_CHANGE_HEADINGS[language] | {REPOSITORY_HEADINGS[language]: "Repository"}
    sections: dict[str, ChangelogSection] = {}
    section: ChangelogSection | None = None
    category: str | None = None
    categories: set[str] = set()
    recorded_skills: set[str] = set()

    for number, line, fenced in changelog_lines(path.read_text(encoding="utf-8"), path):
        location = f"{path}:{number}"
        if fenced:
            if section is not None:
                if category != "Repository":
                    raise ValueError(f"{location}: fenced examples belong in Repository changes")
                section.lines.append(line)
            continue

        heading = HEADING.fullmatch(line)
        if heading and heading[1] == "##":
            version = (heading[2] or "").strip()
            if not SEMVER_PATTERN.fullmatch(version):
                raise ValueError(f"{location}: expected an exact SemVer heading")
            if version in sections:
                raise ValueError(f"{location}: duplicate version {version}")
            section = sections[version] = ChangelogSection()
            category = None
            categories.clear()
            recorded_skills.clear()
            continue

        if heading:
            label = (heading[2] or "").strip()
            if section is None:
                raise ValueError(f"{location}: category must follow a version heading")
            category = headings.get(label)
            if category is None or category in categories:
                raise ValueError(f"{location}: unknown or repeated category {label!r}")
            categories.add(category)
        elif section is None:
            continue
        elif line.strip():
            if category is None:
                raise ValueError(f"{location}: record must be under a category heading")
            if category != "Repository":
                add_record(section.changes, category, line, location, recorded_skills)
        section.lines.append(line)

    if not sections:
        raise ValueError(f"{path}: at least one version section is required")
    return sections


def add_record(
    changes: CatalogChanges,
    category: str,
    line: str,
    location: str,
    recorded_skills: set[str],
) -> None:
    match = RECORD.fullmatch(line)
    if not match:
        raise ValueError(f"{location}: expected a skill and its version or old → new versions")
    name, version, new_version = match.groups()
    if name in recorded_skills or len(name) > 64:
        raise ValueError(f"{location}: invalid or repeated skill name {name!r}")
    if not SEMVER_PATTERN.fullmatch(version):
        raise ValueError(f"{location}: invalid skill version {version!r}")
    if category == "Changed":
        if not new_version or new_version == version or not SEMVER_PATTERN.fullmatch(new_version):
            raise ValueError(f"{location}: Changed requires two different valid versions")
        if semver_precedence(new_version) < semver_precedence(version):
            raise ValueError(f"{location}: skill {name} cannot decrease its version")
        changes.changed[name] = version, new_version
    else:
        if new_version is not None:
            raise ValueError(f"{location}: {category} requires exactly one version")
        target = changes.added if category == "Added" else changes.removed
        target[name] = version
    recorded_skills.add(name)


def read_changelogs(
    root: Path,
) -> tuple[dict[str, ChangelogSection], dict[str, ChangelogSection]]:
    """Check that the two language editions describe identical versions and skill changes."""
    russian_path = root / "CHANGELOG.md"
    english_path = root / "CHANGELOG_EN.md"
    for path in (russian_path, english_path):
        if not path.is_file():
            raise ValueError(f"{path}: missing required catalog changelog")
    if errors := validate_translation_hash(russian_path, english_path):
        raise ValueError("\n".join(errors))
    russian = parse_changelog(russian_path, "ru")
    english = parse_changelog(english_path, "en")
    if list(russian) != list(english):
        raise ValueError("catalog changelog versions differ between Russian and English")
    for version, section in russian.items():
        if section.changes != english[version].changes:
            raise ValueError(f"{version}: skill changes differ between Russian and English")
    return russian, english


def validate_history_order(
    previous: Mapping[str, object], current: Mapping[str, object], location: str
) -> None:
    """Keep every published version section in its original relative order."""
    if missing := previous.keys() - current.keys():
        raise ValueError(f"{location}: missing published versions: {', '.join(sorted(missing))}")
    if [version for version in current if version in previous] != list(previous):
        raise ValueError(f"{location}: published version history was reordered")


def validate_catalog_history(
    previous: Mapping[str, ChangelogSection], current: Mapping[str, ChangelogSection]
) -> None:
    """Protect the published version sections and the recorded catalog deltas."""
    validate_history_order(previous, current, "catalog changelog")
    for version, section in previous.items():
        candidate = current[version]
        original_notes = "\n".join(section.lines).strip()
        candidate_notes = "\n".join(candidate.lines).strip()
        if section.changes != candidate.changes or original_notes != candidate_notes:
            raise ValueError(f"catalog changelog: published version {version} was changed")


def catalog_delta(previous: dict[str, str], current: dict[str, str]) -> CatalogChanges:
    """Compare published skill names and versions, independently of the catalog version."""
    for name in sorted(previous.keys() & current.keys()):
        if semver_precedence(current[name]) < semver_precedence(previous[name]):
            raise ValueError(
                f"skill {name} cannot decrease its version from {previous[name]} to {current[name]}"
            )
    return CatalogChanges(
        added={name: current[name] for name in sorted(current.keys() - previous.keys())},
        changed={
            name: (previous[name], current[name])
            for name in sorted(previous.keys() & current.keys())
            if previous[name] != current[name]
        },
        removed={name: previous[name] for name in sorted(previous.keys() - current.keys())},
    )


def release_notes(root: Path, tag: str, previous: dict[str, str], current: dict[str, str]) -> str:
    """Return bilingual notes only when the exact tagged section matches the catalog delta."""
    version = require_release_tag(tag)
    russian, english = read_changelogs(root)
    if version not in english:
        raise ValueError(f"{tag}: both catalog changelogs need a section for {version}")
    if not current:
        raise ValueError("a public release must contain at least one skill")
    expected = catalog_delta(previous, current)
    if actual := describe_difference(expected, english[version].changes):
        raise ValueError(f"{tag}: changelog does not match the catalog: {actual}")

    def format_section(heading: str, section: ChangelogSection) -> str:
        return f"## {heading}\n\n" + "\n".join(section.lines).strip()

    return (
        format_section("English", english[version])
        + "\n\n"
        + format_section("Русский", russian[version])
        + "\n"
    )


def describe_difference(expected: CatalogChanges, actual: CatalogChanges) -> str:
    """Explain missing, extra, or inaccurate skill records in the tagged section."""
    errors: list[str] = []
    for category in ("added", "changed", "removed"):
        wanted = getattr(expected, category)
        present = getattr(actual, category)
        for name in sorted(wanted.keys() | present.keys()):
            if wanted.get(name) != present.get(name):
                errors.append(
                    f"{category} {name}: expected {wanted.get(name)!r}, found {present.get(name)!r}"
                )
    return "; ".join(errors)


def main(argv: list[str] | None = None) -> int:
    """Validate the local catalog changelog pair without consulting Git."""
    parser = argparse.ArgumentParser(description="Validate both catalog changelogs.")
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    try:
        read_changelogs(args.root)
    except (OSError, ValueError) as error:
        print(f"Catalog changelog error: {error}", file=sys.stderr)
        return 1
    print("Validated both catalog changelogs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
