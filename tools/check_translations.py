"""Ensure Russian Markdown sources have current English counterparts."""

from __future__ import annotations

import hashlib
import re
import stat
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

ROOT_DOCUMENTS = (
    "README.md",
    "AGENTS.md",
    "CODESTYLE.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
)
TRANSLATED_DIRECTORIES = (Path("docs"), Path("src/templates"))
BILINGUAL_ISSUE_TEMPLATES = frozenset(
    (Path("docs/issue-templates/Bug.md"), Path("docs/issue-templates/Feature.md")),
)
HASH_PATTERN = re.compile(r"^<!-- source-sha256: ([a-f0-9]{64}) -->\n")


def validate_translations(root: Path, *, inventory: Iterable[Path] | None = None) -> list[str]:
    """Return errors for missing, unpaired, or stale English Markdown files."""
    errors: list[str] = []
    files = scan_documentation(root, errors) if inventory is None else inventory
    paired_documents = {
        path
        for path in files
        if path.suffix == ".md" and path.relative_to(root) not in BILINGUAL_ISSUE_TEMPLATES
    }

    expected_english: set[Path] = set()
    for source in sorted(path for path in paired_documents if not path.name.endswith("_EN.md")):
        english = english_path_for(source)
        expected_english.add(english)
        if english not in paired_documents:
            errors.append(f"{source}: missing English translation {english.name}")
            continue
        errors.extend(validate_translation_hash(source, english))

    for english in sorted(path for path in paired_documents if path.name.endswith("_EN.md")):
        if english not in expected_english:
            source = source_path_for(english)
            errors.append(f"{english}: English translation has no source document {source.name}")
    return errors


def scan_documentation(root: Path, errors: list[str]) -> list[Path]:
    """Return one inventory of regular files for translation checks and Pages."""
    files = []
    for filename in ROOT_DOCUMENTS:
        source = root / filename
        for document in (source, english_path_for(source)):
            kind = checked_path_kind(document, errors)
            if kind == "file":
                files.append(document)
            elif kind == "directory":
                errors.append(f"{document}: expected a regular file")
    for relative_directory in TRANSLATED_DIRECTORIES:
        directory = root
        for name in relative_directory.parts:
            directory /= name
            kind = checked_path_kind(directory, errors)
            if kind != "directory":
                if kind == "file":
                    errors.append(f"{directory}: expected a directory")
                break
        else:
            files.extend(scan_plain_tree(directory, errors))
    return sorted(files)


def scan_plain_tree(root: Path, errors: list[str]) -> list[Path]:
    """List regular files without following filesystem links or special entries."""
    files = []
    pending = [root]
    while pending:
        directory = pending.pop()
        try:
            entries = sorted(directory.iterdir())
        except OSError as error:
            errors.append(f"{directory}: cannot scan documentation: {error}")
            continue
        for entry in entries:
            kind = checked_path_kind(entry, errors)
            if kind == "directory":
                pending.append(entry)
            elif kind == "file":
                files.append(entry)
    return files


def checked_path_kind(path: Path, errors: list[str]) -> Literal["directory", "file"] | None:
    """Classify a filesystem entry before reading or traversing it."""
    try:
        details = path.lstat()
    except FileNotFoundError:
        return None
    except OSError as error:
        errors.append(f"{path}: cannot inspect documentation: {error}")
        return None
    attributes = getattr(details, "st_file_attributes", 0)
    if stat.S_ISLNK(details.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        errors.append(f"{path}: symbolic links and reparse points are not allowed")
    elif stat.S_ISDIR(details.st_mode):
        return "directory"
    elif stat.S_ISREG(details.st_mode):
        return "file"
    else:
        errors.append(f"{path}: expected a regular file or directory")
    return None


def english_path_for(source: Path) -> Path:
    """Return the conventional English translation path for a Russian source."""
    return source.with_name(f"{source.stem}_EN.md")


def source_path_for(english: Path) -> Path:
    """Return the Russian source path corresponding to an English document."""
    source_stem = english.stem.removesuffix("_EN")
    return english.with_name(f"{source_stem}.md")


def validate_translation_hash(source: Path, english: Path) -> list[str]:
    """Check that an English document records its source's current SHA-256."""
    errors = []
    contents = []
    for path in (source, english):
        kind = checked_path_kind(path, errors)
        if kind != "file":
            if not any(error.startswith(f"{path}:") for error in errors):
                errors.append(f"{path}: expected a regular file")
            continue
        try:
            data = path.read_bytes()
            decoded = data.decode("utf-8")
        except UnicodeDecodeError:
            errors.append(f"{path}: Markdown must be UTF-8 encoded")
            continue
        except OSError as error:
            errors.append(f"{path}: cannot read Markdown: {error}")
            continue
        if "\r" in decoded:
            errors.append(f"{path}: invalid line endings; save as LF")
        contents.append(data)
    if errors:
        return errors

    source_bytes, english_bytes = contents
    match = HASH_PATTERN.match(english_bytes.decode("utf-8"))
    if match is None:
        return [f"{english}: missing source-sha256 header"]

    expected_hash = hashlib.sha256(source_bytes).hexdigest()
    if match.group(1) != expected_hash:
        return [f"{english}: source-sha256 does not match {source.name}"]
    return []


def source_hash(source: Path) -> str:
    """Return the SHA-256 hash of the source file's bytes."""
    return hashlib.sha256(source.read_bytes()).hexdigest()


def main() -> int:
    errors = validate_translations(Path.cwd())
    if errors:
        print("Translation validation failed:", file=sys.stderr)
        print(*[f"- {error}" for error in errors], sep="\n", file=sys.stderr)
        return 1
    print("Validated Russian and English documentation pairs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
