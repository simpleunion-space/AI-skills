from pathlib import Path

import pytest
from changelog_fixtures import write_changelog_pair

from tools.changelog import catalog_delta, read_changelogs, release_notes, validate_catalog_history

TICK = chr(96)


def versioned(name: str, *versions: str) -> str:
    values = " → ".join(f"{TICK}{version}{TICK}" for version in versions)
    return f"- {TICK}{name}{TICK} {values}"


def write_logs(root: Path, common: str, en: str = "", ru: str = "") -> None:
    russian = (
        common.replace("### Added\n", "### Добавлено\n")
        .replace("### Changed\n", "### Изменено\n")
        .replace("### Removed\n", "### Удалено\n")
        .replace("### Repository\n", "### Изменения репозитория\n")
    )
    write_changelog_pair(
        root, "# История изменений\n\n" + russian + ru, "# Changelog\n\n" + common + en
    )


def test_first_release_uses_only_exact_tagged_section(tmp_path: Path) -> None:
    section = (
        "## 2.0.0\n\n### Repository\n\n- Work for another version.\n\n"
        "## 1.0.0-rc.2+docs.7\n\n### Added\n\n"
        + versioned("plain-skill", "4.1.0")
        + "\n\n### Repository\n\n"
    )
    write_logs(tmp_path, section, "- Build the site.\n", "- Собран сайт.\n")
    notes = release_notes(tmp_path, "v1.0.0-rc.2+docs.7", {}, {"plain-skill": "4.1.0"})

    assert "Work for another version." not in notes
    assert "Build the site." in notes
    assert "Собран сайт." in notes
    assert versioned("plain-skill", "4.1.0") in notes
    assert "### Added" in notes
    assert "### Добавлено" in notes
    assert "### Изменения репозитория" in notes
    assert "source-sha256" not in notes
    with pytest.raises(ValueError, match=r"section for 1\.0\.0"):
        release_notes(tmp_path, "v1.0.0", {}, {"plain-skill": "4.1.0"})


def test_release_validates_additions_removals_and_updates(tmp_path: Path) -> None:
    entries = (
        "## 3.2.0\n\n### Added\n\n"
        + versioned("new-skill", "5.0.0-rc.3")
        + "\n\n### Changed\n\n"
        + versioned("updated-skill", "1.0.0", "1.1.0")
        + "\n\n### Removed\n\n"
        + versioned("retired-skill", "2.3.0")
        + "\n"
    )
    write_logs(tmp_path, entries)
    prior = {"updated-skill": "1.0.0", "retired-skill": "2.3.0", "kept-skill": "2.7.1"}
    current = {"updated-skill": "1.1.0", "new-skill": "5.0.0-rc.3", "kept-skill": "2.7.1"}

    assert versioned("retired-skill", "2.3.0") in release_notes(tmp_path, "v3.2.0", prior, current)
    with pytest.raises(ValueError, match="removed retired-skill"):
        release_notes(tmp_path, "v3.2.0", {**prior, "retired-skill": "2.4.0"}, current)
    with pytest.raises(ValueError, match="changed kept-skill"):
        release_notes(tmp_path, "v3.2.0", prior, {**current, "kept-skill": "2.8.0"})
    with pytest.raises(ValueError, match="added new-skill"):
        release_notes(tmp_path, "v3.2.0", {**prior, "new-skill": "5.0.0-rc.3"}, current)


def test_repo_only_release_can_keep_all_skill_versions(tmp_path: Path) -> None:
    write_logs(
        tmp_path, "## 2.0.0\n\n### Repository\n\n", "- Update docs.\n", "- Обновлены docs.\n"
    )
    versions = {"first-skill": "1.4.3", "another-skill": "9.0.0"}
    assert "Update docs." in release_notes(tmp_path, "v2.0.0", versions, versions)
    with pytest.raises(ValueError, match="at least one skill"):
        release_notes(tmp_path, "v2.0.0", {}, {})


def test_catalog_changelog_checks_that_translations_agree(tmp_path: Path) -> None:
    title = "## 1.0.0\n\n### Added\n\n"
    write_logs(
        tmp_path, title, versioned("first-skill", "1.0.0"), versioned("first-skill", "1.1.0")
    )

    with pytest.raises(ValueError, match="skill changes differ"):
        read_changelogs(tmp_path)


def test_catalog_changelog_versions_must_match_in_order(tmp_path: Path) -> None:
    write_changelog_pair(tmp_path, "## 2.0.0\n\n## 1.0.0\n", "## 1.0.0\n\n## 2.0.0\n")
    with pytest.raises(ValueError, match="catalog changelog versions differ"):
        read_changelogs(tmp_path)


def test_catalog_changelog_checks_presence_and_hash_of_translation(tmp_path: Path) -> None:
    write_logs(tmp_path, "## 1.0.0\n")
    (tmp_path / "CHANGELOG.md").write_bytes(b"## 1.1.0\n")
    with pytest.raises(ValueError, match="source-sha256 does not match"):
        read_changelogs(tmp_path)
    (tmp_path / "CHANGELOG_EN.md").unlink()
    with pytest.raises(ValueError, match="CHANGELOG_EN.md: missing required catalog changelog"):
        read_changelogs(tmp_path)


@pytest.mark.parametrize(("ru", "en"), [("Repository", "Repository"), ("Добавлено", "Добавлено")])
def test_rejects_catalog_changelog_categories_in_wrong_language(
    tmp_path: Path, ru: str, en: str
) -> None:
    write_changelog_pair(tmp_path, f"## 1.0.0\n\n### {ru}\n", f"## 1.0.0\n\n### {en}\n")
    with pytest.raises(ValueError, match="unknown or repeated category"):
        read_changelogs(tmp_path)


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("## v1.0.0\n", "exact SemVer"),
        ("## 1.0.0\n\n## 1.0.0\n", "duplicate version"),
        ("## 1.0.0\n\n## Unreleased\n", "exact SemVer"),
        ("##\tЧерновик\n", "exact SemVer"),
        ("## 1.0.0\n\n### Changed\n\n" + versioned("skill", "1.0.0"), "two different"),
        ("## 1.0.0\n\n### Added\n\n" + versioned("skill", "01.0.0"), "invalid skill version"),
        (
            "## 1.0.0\n\n### Added\n\n"
            + versioned("skill", "1.0.0")
            + "\n\n### Removed\n\n"
            + versioned("skill", "1.0.0"),
            "repeated skill name",
        ),
    ],
)
def test_malformed_catalog_changelog_fails(tmp_path: Path, text: str, error: str) -> None:
    write_logs(tmp_path, text)

    with pytest.raises(ValueError, match=error):
        read_changelogs(tmp_path)


def test_repository_examples_do_not_create_version_or_category_headings(tmp_path: Path) -> None:
    fence = 3 * TICK
    text = f"## 1.0.0\n\n### Repository\n\n{fence}markdown\n## 9.9.9\n### Unknown\n{fence}\n"
    write_logs(tmp_path, text)

    russian, _ = read_changelogs(tmp_path)
    assert list(russian) == ["1.0.0"]


def test_commented_catalog_changes_do_not_count_toward_release(tmp_path: Path) -> None:
    write_logs(
        tmp_path,
        "## 1.0.0\n\n### Repository\n\n<!--\n### Added\n"
        + versioned("hidden", "1.0.0")
        + "\n-->\n\n- Public note.\n",
    )
    with pytest.raises(ValueError, match="added hidden"):
        release_notes(tmp_path, "v1.0.0", {}, {"hidden": "1.0.0"})
    notes = release_notes(tmp_path, "v1.0.0", {"kept": "1.0.0"}, {"kept": "1.0.0"})
    assert "Public note" in notes
    assert "hidden" not in notes


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ("<!--\n### Added\n", "unclosed HTML comment"),
        ("<h3>Added</h3>\n", "raw HTML"),
    ],
)
def test_rejects_malformed_or_raw_catalog_structure(tmp_path: Path, body: str, error: str) -> None:
    write_logs(tmp_path, "## 1.0.0\n\n### Repository\n\n" + body)
    with pytest.raises(ValueError, match=error):
        read_changelogs(tmp_path)


def test_a_catalog_change_cannot_reduce_semver_precedence(tmp_path: Path) -> None:
    write_logs(
        tmp_path,
        "## 2.0.0\n\n### Changed\n\n" + versioned("skill", "1.0.0", "1.0.0-rc.2") + "\n",
    )
    with pytest.raises(ValueError, match="cannot decrease"):
        read_changelogs(tmp_path)
    with pytest.raises(ValueError, match="cannot decrease"):
        catalog_delta({"skill": "1.0.0"}, {"skill": "0.9.9"})


def test_a_catalog_change_can_use_equal_precedence_build_metadata(tmp_path: Path) -> None:
    change = versioned("skill", "1.0.0+build.2", "1.0.0+build.1")
    write_logs(tmp_path, "## 2.0.0\n\n### Changed\n\n" + change + "\n")
    notes = release_notes(
        tmp_path, "v2.0.0", {"skill": "1.0.0+build.2"}, {"skill": "1.0.0+build.1"}
    )
    assert change in notes


def test_published_catalog_history_must_be_retained(tmp_path: Path) -> None:
    original = "## 1.0.0\n\n### Added\n\n" + versioned("skill", "1.0.0") + "\n"
    write_logs(tmp_path, original)
    previous, _ = read_changelogs(tmp_path)
    update = "## 1.1.0\n\n### Repository\n\n- New note.\n\n"
    write_logs(tmp_path, update + original)
    current, _ = read_changelogs(tmp_path)
    validate_catalog_history(previous, current)
    with pytest.raises(ValueError, match="missing published versions: 1.0.0"):
        validate_catalog_history(previous, {"1.1.0": current["1.1.0"]})
    write_logs(tmp_path, original.replace("`skill`", "`other-skill`"))
    changed, _ = read_changelogs(tmp_path)
    with pytest.raises(ValueError, match="published version 1.0.0 was changed"):
        validate_catalog_history(previous, changed)
