import os
from pathlib import Path

import pytest

from tools.check_translations import source_hash, validate_translation_hash, validate_translations


def write_translation_pair(root: Path, source_contents: str, hash_value: str | None = None) -> None:
    source = root / "README.md"
    source.write_text(source_contents, encoding="utf-8")
    recorded_hash = hash_value if hash_value is not None else source_hash(source)
    (root / "README_EN.md").write_text(
        f"<!-- source-sha256: {recorded_hash} -->\n\n# English\n",
        encoding="utf-8",
    )


def test_current_translation_hash_passes(tmp_path: Path) -> None:
    write_translation_pair(tmp_path, "# Русский\n")
    assert validate_translations(tmp_path) == []


def test_stale_translation_hash_fails(tmp_path: Path) -> None:
    write_translation_pair(tmp_path, "# Русский\n", hash_value="0" * 64)
    errors = validate_translations(tmp_path)
    assert any("source-sha256 does not match" in error for error in errors)


def test_missing_translation_fails(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Русский\n", encoding="utf-8")
    errors = validate_translations(tmp_path)
    assert any("missing English translation" in error for error in errors)


def test_line_endings_are_reported_separately_from_a_stale_hash(tmp_path: Path) -> None:
    write_translation_pair(tmp_path, "# Русский\n")
    for path in tmp_path.glob("*.md"):
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    errors = validate_translations(tmp_path)
    assert len(errors) == 2
    assert all("save as LF" in error for error in errors)


def test_changelog_is_subject_to_translation_validation(tmp_path: Path) -> None:
    (tmp_path / "CHANGELOG.md").write_text("# История\n", encoding="utf-8")
    assert any("CHANGELOG_EN.md" in error for error in validate_translations(tmp_path))


@pytest.mark.parametrize("linked_type", ["file", "directory", "parent"])
def test_linked_documentation_is_rejected_before_hashing(tmp_path: Path, linked_type: str) -> None:
    root = tmp_path / "project"
    root.mkdir()
    outside = tmp_path / "unrelated"
    outside.mkdir()
    marker = outside / "unrelated.md"
    marker.write_bytes(b"\xff")
    docs = root / "docs"
    if linked_type == "file":
        docs.mkdir()
        link, target = docs / marker.name, marker
    elif linked_type == "parent":
        (outside / "templates").mkdir()
        link, target = root / "src", outside
    else:
        link, target = docs, outside
    try:
        link.symlink_to(target, target_is_directory=linked_type != "file")
    except OSError as error:
        pytest.skip(f"Cannot create a symbolic link: {error}")

    errors = validate_translations(root)

    assert len(errors) == 1
    assert f"{link}: symbolic links and reparse points" in errors[0]
    if linked_type == "file":
        errors = validate_translation_hash(link, marker)
        assert any("symbolic links and reparse points" in error for error in errors)
        assert not any(error.startswith(f"{link}: Markdown must") for error in errors)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="POSIX special file")
def test_doc_inventory_rejects_special_files(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    pipe = docs / "waiting.txt"
    os.mkfifo(pipe)

    errors = validate_translations(tmp_path)

    assert errors == [f"{pipe}: expected a regular file or directory"]
