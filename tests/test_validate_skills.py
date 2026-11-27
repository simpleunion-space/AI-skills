import os
import re
from pathlib import Path

import pytest
from changelog_fixtures import write_changelog_pair, write_skill_changelogs

from tools.validate_skills import (
    load_catalog,
    validate_catalog,
    validate_frontmatter,
    validate_skill_history,
)

FIXTURES = Path(__file__).parent / "fixtures" / "skills"


def test_valid_skill_catalog_passes() -> None:
    assert validate_catalog(FIXTURES / "valid" / "skills") == []


@pytest.mark.parametrize(
    ("case", "expected_message"),
    [
        ("bad-name", "name must use lowercase letters, digits, and single hyphens"),
        ("missing-description", "description must be a non-empty string"),
        ("invalid-yaml", "invalid YAML frontmatter"),
        ("mismatched-name", "name must match directory"),
        ("broken-link", "linked path does not exist"),
        ("missing-version", "metadata.version is required"),
        ("invalid-version", "metadata.version must be a valid SemVer 2.0 version"),
    ],
)
def test_invalid_skill_catalogs_report_expected_error(case: str, expected_message: str) -> None:
    errors = validate_catalog(FIXTURES / "invalid" / case / "skills")
    assert len(errors) == 1
    assert expected_message in errors[0]


def test_missing_catalog_is_reported(tmp_path: Path) -> None:
    errors = validate_catalog(tmp_path / "missing")
    assert errors == [f"Skill catalog does not exist or is not a directory: {tmp_path / 'missing'}"]


@pytest.mark.parametrize(
    "version",
    [
        "0.0.0",
        "1.0.0",
        "12.34.56-rc.1",
        "2.4.6-alpha-1+build.9",
        "3.2.1-0+001",
    ],
)
def test_semver_versions_are_accepted(version: str, tmp_path: Path) -> None:
    errors = validate_frontmatter(
        tmp_path / "versioned-skill",
        tmp_path / "versioned-skill" / "SKILL.md",
        {
            "name": "versioned-skill",
            "description": "Validate the accepted SemVer 2.0 forms.",
            "metadata": {"version": version, "author": "example-org"},
        },
    )
    assert errors == []


@pytest.mark.parametrize(
    "metadata, expected_message",
    [
        (None, "metadata must be a mapping"),
        ({}, "metadata.version is required"),
        ({"version": 1}, "metadata keys and values must be strings"),
        ({"version": "01.0.0"}, "metadata.version must be a valid SemVer 2.0 version"),
        ({"version": "1.0.0-01"}, "metadata.version must be a valid SemVer 2.0 version"),
        ({"version": "v1.0.0"}, "metadata.version must be a valid SemVer 2.0 version"),
        ({"version": "1.0.0 "}, "metadata.version must be a valid SemVer 2.0 version"),
        ({"version": "١.0.0"}, "metadata.version must be a valid SemVer 2.0 version"),
    ],
)
def test_invalid_semver_metadata_is_rejected(
    metadata: object,
    expected_message: str,
    tmp_path: Path,
) -> None:
    errors = validate_frontmatter(
        tmp_path / "versioned-skill",
        tmp_path / "versioned-skill" / "SKILL.md",
        {
            "name": "versioned-skill",
            "description": "Validate invalid SemVer 2.0 forms.",
            "metadata": metadata,
        },
    )
    assert any(expected_message in error for error in errors)


def test_top_level_version_is_not_a_supported_frontmatter_field(tmp_path: Path) -> None:
    errors = validate_frontmatter(
        tmp_path / "versioned-skill",
        tmp_path / "versioned-skill" / "SKILL.md",
        {
            "name": "versioned-skill",
            "description": "Reject a nonportable top-level version field.",
            "version": "1.0.0",
            "metadata": {"version": "1.0.0"},
        },
    )
    assert any("unsupported frontmatter fields: version" in error for error in errors)


@pytest.fixture
def authored_skill(tmp_path: Path) -> Path:
    root = tmp_path / "catalog" / "example"
    root.mkdir(parents=True)
    write_skill(root, "# Instructions")
    write_skill_changelogs(root, "1.0.0")
    return root


def write_skill(root: Path, body: str, *, extra_yaml: str = "") -> None:
    (root / "SKILL.md").write_text(
        "---\n"
        f"name: {root.name}\n"
        "description: Demonstrate skill validation.\n"
        "metadata:\n"
        '  version: "1.0.0"\n'
        f"{extra_yaml}"
        "---\n\n"
        f"{body}\n",
        encoding="utf-8",
    )


@pytest.mark.parametrize(
    ("extra_yaml", "diagnostic"),
    [
        ("12: unexpected\n", "YAML mapping keys must be strings"),
        ("name: second-name\n", "duplicate YAML key: 'name'"),
        ('  version: "1.0.1"\n', "duplicate YAML key: 'version'"),
        ("compatibility: null\n", "compatibility must be a non-empty string"),
        ('compatibility: "   "\n', "compatibility must be a non-empty string"),
        ("allowed-tools: [Read, Write]\n", "allowed-tools must be a non-empty string"),
        ('license: "<<FILL_LICENSE>>"\n', "unresolved template placeholder"),
    ],
)
def test_strict_yaml(authored_skill: Path, extra_yaml: str, diagnostic: str) -> None:
    write_skill(authored_skill, "# Instructions", extra_yaml=extra_yaml)
    assert any(diagnostic in message for message in validate_catalog(authored_skill.parent))


def test_rejects_reserved_skill_name(authored_skill: Path) -> None:
    root = authored_skill.rename(authored_skill.parent / "index")
    write_skill(root, "# Instructions")
    assert any("reserved for the catalog page" in error for error in validate_catalog(root.parent))


def test_resolves_markdown_links_references_and_anchors(authored_skill: Path) -> None:
    reference = authored_skill / "references" / "example guide.md"
    reference.parent.mkdir()
    reference.write_text(
        "# Édition 安全\n\n[Back](../SKILL.md#instructions)\n\n## Repeat\n\n## Repeat\n",
        encoding="utf-8",
    )
    write_skill(
        authored_skill,
        "# Instructions\n\n"
        "[Example][guide] then [back to instructions](#instructions).\n\n"
        "[Repeated heading](references/example%20guide.md#repeat-1)\n\n"
        '[guide]: <references/example guide.md#%C3%A9dition-%E5%AE%89%E5%85%A8> "Reference"\n\n'
        "Ignore inline \x60[gone](missing.md)\x60.\n\n"
        "> \x60\x60\x60md\n> [Ignore a fenced example](absent.md)\n> \x60\x60\x60",
    )

    skills = load_catalog(authored_skill.parent)
    assert len(skills) == 1
    assert all(path.is_absolute() for path in skills[0].files)
    assert skills[0].files == (
        authored_skill / "CHANGELOG.md",
        authored_skill / "CHANGELOG_EN.md",
        authored_skill / "SKILL.md",
        reference,
    )


@pytest.mark.parametrize(
    ("link", "diagnostic"),
    [
        ("[Broken][one]\n\n[one]: missing.md", "linked path does not exist"),
        ("[Broken](#missing)", "linked Markdown anchor does not exist"),
        ("[Escape](../secret.md)", "link escapes skill root"),
        ("[Escape](%2e%2e/secret.md)", "link escapes skill root"),
        ("[Absolute](%2Fetc%2Fhosts)", "link must be relative"),
        ("[Unverified](https://example.com/)", "link must be relative"),
        ("![Image](missing.png)", "linked path does not exist"),
    ],
)
def test_rejects_bad_markdown_links(authored_skill: Path, link: str, diagnostic: str) -> None:
    write_skill(authored_skill, f"# Instructions\n\n{link}")
    assert any(diagnostic in error for error in validate_catalog(authored_skill.parent))


def test_rejects_case_mismatched_paths(authored_skill: Path) -> None:
    (authored_skill / "Guide.md").write_text("# Guide\n", encoding="utf-8")
    write_skill(authored_skill, "# Instructions\n\n[See guide](guide.md)")
    assert any(
        "linked path does not exist" in error for error in validate_catalog(authored_skill.parent)
    )


@pytest.mark.parametrize("subject", ["catalog", "skill", "file"])
def test_rejects_symlinks(authored_skill: Path, tmp_path: Path, subject: str) -> None:
    if subject == "catalog":
        catalog = tmp_path / "alias"
        catalog.symlink_to(authored_skill.parent, target_is_directory=True)
    elif subject == "skill":
        catalog = tmp_path / "alias"
        catalog.mkdir()
        (catalog / "example").symlink_to(authored_skill, target_is_directory=True)
    else:
        catalog = authored_skill.parent
        (authored_skill / "link").symlink_to(authored_skill / "SKILL.md")
    assert any("symbolic links" in error for error in validate_catalog(catalog))


@pytest.mark.parametrize("filename", ["COM1.txt", "foo.", "foo\\bar", "e\u0301.md"])
def test_rejects_nonportable_paths(authored_skill: Path, filename: str) -> None:
    (authored_skill / filename).touch()
    errors = validate_catalog(authored_skill.parent)
    assert any("nonportable path component" in error for error in errors)


def test_rejects_case_insensitive_name_collision(authored_skill: Path) -> None:
    (authored_skill / "foo").touch()
    (authored_skill / "FOO").touch()
    assert any("name collision" in error for error in validate_catalog(authored_skill.parent))


def test_rejects_special_files(authored_skill: Path) -> None:
    os.mkfifo(authored_skill / "named-pipe")
    errors = validate_catalog(authored_skill.parent)
    assert any("regular file or directory" in error for error in errors)


@pytest.mark.parametrize(
    ("source", "diagnostic"),
    [
        ("", "YAML root must be a mapping"),
        ("interface: []", "interface must be a mapping"),
        ("interface:\n  icon_small: ./assets/missing.svg", "icon does not exist"),
        ('policy:\n  allow_implicit_invocation: "false"', "requires boolean"),
        ("dependencies:\n  tools:\n    - type: http\n      value: editor", "requires an MCP tool"),
        ("policy: {}\npolicy: {}", "duplicate YAML key"),
    ],
)
def test_validates_openai_metadata(authored_skill: Path, source: str, diagnostic: str) -> None:
    agents = authored_skill / "agents"
    agents.mkdir()
    (agents / "openai.yaml").write_text(source, encoding="utf-8")
    assert any(diagnostic in error for error in validate_catalog(authored_skill.parent))


@pytest.mark.parametrize("filename", ["CHANGELOG.md", "CHANGELOG_EN.md"])
def test_requires_both_skill_changelogs(authored_skill: Path, filename: str) -> None:
    (authored_skill / filename).unlink()
    errors = validate_catalog(authored_skill.parent)
    assert any(f"missing required {filename}" in error for error in errors)


@pytest.mark.parametrize("heading", ["Unreleased", "Черновик", "v1.0.0"])
def test_rejects_non_semver_changelog_headings(authored_skill: Path, heading: str) -> None:
    write_skill_changelogs(authored_skill, heading)
    assert any("unique SemVer" in error for error in validate_catalog(authored_skill.parent))


def test_changelog_version_must_match_frontmatter(authored_skill: Path) -> None:
    write_skill_changelogs(authored_skill, "0.9.9")
    assert any(
        "entries for version 1.0.0" in error for error in validate_catalog(authored_skill.parent)
    )


def test_current_version_cannot_use_an_older_changelog_section(authored_skill: Path) -> None:
    write_changelog_pair(
        authored_skill,
        "## 2.0.0\n\n### Добавлено\n\n- Новая возможность.\n\n## 1.0.0\n",
        "## 2.0.0\n\n### Added\n\n- New capability.\n\n## 1.0.0\n",
    )
    with pytest.raises(ValueError, match="in its first version section"):
        load_catalog(authored_skill.parent)


def test_skill_changelog_versions_must_match_in_order(authored_skill: Path) -> None:
    write_changelog_pair(
        authored_skill,
        "## 1.0.0\n\n### Добавлено\n\n- Возможность.\n\n## 0.9.0\n\n## 0.8.0\n",
        "## 1.0.0\n\n### Added\n\n- Capability.\n\n## 0.8.0\n\n## 0.9.0\n",
    )
    with pytest.raises(ValueError, match="skill changelog versions differ"):
        load_catalog(authored_skill.parent)


def test_rejects_duplicate_skill_changelog_versions(authored_skill: Path) -> None:
    contents = "## 1.0.0\n\n## 1.0.0\n"
    write_changelog_pair(authored_skill, contents, contents)
    assert any("unique SemVer" in error for error in validate_catalog(authored_skill.parent))


def test_requires_current_hash_for_skill_changelog_translation(authored_skill: Path) -> None:
    source = authored_skill / "CHANGELOG.md"
    source.write_bytes(source.read_bytes() + "\n- Уточнение.\n".encode())
    assert any(
        "source-sha256 does not match" in error for error in validate_catalog(authored_skill.parent)
    )


@pytest.mark.parametrize(("ru", "en"), [("Added", "Added"), ("Добавлено", "Добавлено")])
def test_rejects_skill_changelog_categories_in_wrong_language(
    authored_skill: Path, ru: str, en: str
) -> None:
    write_changelog_pair(
        authored_skill,
        f"## 1.0.0\n\n### {ru}\n\n- Возможность.\n",
        f"## 1.0.0\n\n### {en}\n\n- Capability.\n",
    )
    assert any(
        "unknown change category" in error for error in validate_catalog(authored_skill.parent)
    )


def test_skill_changelog_requires_replacing_template_text(authored_skill: Path) -> None:
    write_changelog_pair(
        authored_skill,
        "## 1.0.0\n\n### Добавлено\n\n- <<FILL_FIRST_CAPABILITY>>\n",
        "## 1.0.0\n\n### Added\n\n- <<FILL_FIRST_CAPABILITY>>\n",
    )
    errors = validate_catalog(authored_skill.parent)
    assert any("CHANGELOG.md: unresolved template placeholder" in error for error in errors)
    assert any("CHANGELOG_EN.md: unresolved template placeholder" in error for error in errors)


@pytest.mark.parametrize(
    "filename",
    [".env", ".ENV.production", "Thumbs.db", ".netrc", "dummy.key", "dummy.PEM", "demo.pyd"],
)
def test_rejects_local_configuration_files(authored_skill: Path, filename: str) -> None:
    assets = authored_skill / "assets"
    assets.mkdir()
    (assets / filename).touch()
    assert any("local configuration or cache" in e for e in validate_catalog(authored_skill.parent))


@pytest.mark.parametrize("name", ["__pycache__", ".pytest_cache", "node_modules", ".vscode"])
def test_rejects_local_directories(authored_skill: Path, name: str) -> None:
    (authored_skill / name).mkdir()
    assert any("local configuration or cache" in e for e in validate_catalog(authored_skill.parent))


def test_includes_env_example_in_canonical_inventory(authored_skill: Path) -> None:
    example = authored_skill / ".env.example"
    example.write_text("SERVICE_URL=\n", encoding="utf-8")
    assert example in load_catalog(authored_skill.parent)[0].files


@pytest.mark.parametrize(
    "body",
    [
        "",
        "<!-- invisible instructions -->",
        "<script>ignored()</script>",
        "[id]: guide.md",
        "\u200b",
    ],
)
def test_requires_visible_markdown_instructions(authored_skill: Path, body: str) -> None:
    write_skill(authored_skill, body)
    assert any("contain visible text" in e for e in validate_catalog(authored_skill.parent))


def test_requires_replacing_every_instruction_marker(authored_skill: Path) -> None:
    write_skill(authored_skill, "# Instructions\n\n<<FILL_VALIDATION_AND_FAILURES>>")
    errors = validate_catalog(authored_skill.parent)
    assert any("unresolved template placeholder" in error for error in errors)


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (b"\xef\xbb\xbf# Heading\n", "without a BOM"),
        (b"# Heading \xff\n", "UTF-8 encoded"),
        (b"# Heading\r\n", "use LF line endings"),
        (b"# Heading", "end the file with a newline"),
    ],
)
def test_rejects_noncanonical_markdown(authored_skill: Path, source: bytes, message: str) -> None:
    (authored_skill / "reference.md").write_bytes(source)
    assert any(message in error for error in validate_catalog(authored_skill.parent))


@pytest.mark.parametrize(
    ("extra", "diagnostic"),
    [
        ("## 0.9.0\n", "changelog needs entries for version 0.9.0"),
        (
            "## 0.9.0\n\n### Добавлено\n\n- <!-- no visible text -->\n",
            "must have nonempty list entries",
        ),
        (
            "## 0.9.0\n\n### Добавлено\n\n<ul><li>Новое</li><li></li></ul>\n",
            "instead of raw HTML",
        ),
        (
            "## 0.9.0\n\n### Добавлено\n\n- Новое.\n\n### Добавлено\n\n- Ещё.\n",
            "repeated change category in version 0.9.0",
        ),
    ],
)
def test_validates_historical_changelog_records(
    authored_skill: Path, extra: str, diagnostic: str
) -> None:
    write_changelog_pair(
        authored_skill,
        "## 1.0.0\n\n### Добавлено\n\n- Новая возможность.\n\n" + extra,
        "## 1.0.0\n\n### Added\n\n- New capability.\n\n"
        "## 0.9.0\n\n### Added\n\n- Initial capability.\n",
    )
    assert any(diagnostic in error for error in validate_catalog(authored_skill.parent))


def test_requires_matching_change_categories_in_both_languages(authored_skill: Path) -> None:
    write_changelog_pair(
        authored_skill,
        "## 1.0.0\n\n### Изменено\n\n- Изменена возможность.\n",
        "## 1.0.0\n\n### Added\n\n- Capability added.\n",
    )
    assert any(
        "changelog categories differ" in error for error in validate_catalog(authored_skill.parent)
    )


def test_skill_changelog_requires_visible_markdown_records(authored_skill: Path) -> None:
    write_changelog_pair(
        authored_skill,
        "## 1.0.0\n\n### Добавлено\n\n<!--\n- Скрытая запись.\n-->\n",
        "## 1.0.0\n\n### Added\n\n<!--\n- Hidden entry.\n-->\n",
    )
    with pytest.raises(ValueError, match="nonempty list entries"):
        load_catalog(authored_skill.parent)
    write_changelog_pair(
        authored_skill,
        "<h2>1.0.0</h2>\n\n### Добавлено\n\n- Возможность.\n",
        "<h2>1.0.0</h2>\n\n### Added\n\n- Capability.\n",
    )
    with pytest.raises(ValueError, match="instead of raw HTML"):
        load_catalog(authored_skill.parent)


def test_nested_fences_do_not_supply_skill_changelog_structure(authored_skill: Path) -> None:
    fence = chr(96) * 3
    example = f"    {fence}html\n    <h2>9.9.9</h2>\n    {fence}\n"
    write_changelog_pair(
        authored_skill,
        "## 1.0.0\n\n### Добавлено\n\n- Пример.\n\n" + example,
        "## 1.0.0\n\n### Added\n\n- Example.\n\n" + example,
    )
    assert not validate_catalog(authored_skill.parent)


def test_skill_changelog_rejects_later_section_with_higher_precedence(authored_skill: Path) -> None:
    write_changelog_pair(
        authored_skill,
        "## 1.0.0\n\n### Добавлено\n\n- Возможность.\n\n"
        "## 1.1.0-rc.1\n\n### Добавлено\n\n- Прежняя возможность.\n",
        "## 1.0.0\n\n### Added\n\n- Capability.\n\n"
        "## 1.1.0-rc.1\n\n### Added\n\n- Previous capability.\n",
    )
    with pytest.raises(ValueError, match="descending SemVer order"):
        load_catalog(authored_skill.parent)


def test_preserves_published_skill_versions_and_records(tmp_path: Path) -> None:
    earlier = tmp_path / "earlier" / "sample"
    later = tmp_path / "later" / "sample"
    earlier.mkdir(parents=True)
    later.mkdir(parents=True)
    russian = "## 1.0.0\n\n### Добавлено\n\n- Выполнена задача.\n"
    english = "## 1.0.0\n\n### Added\n\n- Complete the task.\n"
    write_changelog_pair(earlier, russian, english)
    ru_next = "## 2.0.0\n\n### Добавлено\n\n- Новая задача.\n\n"
    en_next = "## 2.0.0\n\n### Added\n\n- New task.\n\n"
    write_changelog_pair(later, ru_next + russian, en_next + english)
    validate_skill_history(earlier.parent, later.parent, ["sample"])
    write_changelog_pair(later, ru_next, en_next)
    with pytest.raises(ValueError, match="missing published versions: 1.0.0"):
        validate_skill_history(earlier.parent, later.parent, ["sample"])
    write_changelog_pair(later, ru_next + russian, en_next + english.replace("task", "job"))
    with pytest.raises(ValueError, match="sample/CHANGELOG_EN.md: published version.*was changed"):
        validate_skill_history(earlier.parent, later.parent, ["sample"])


def test_filled_author_templates_form_a_valid_skill(tmp_path: Path) -> None:
    templates = Path(__file__).resolve().parents[1] / "src/templates/skill"
    new_skill = tmp_path / "example-skill"
    new_skill.mkdir()
    markers = re.compile(r"<<FILL_([A-Z_]+)>>")
    values = {
        "SKILL_NAME": new_skill.name,
        "DESCRIPTION_AND_TRIGGERS": "Collect an inventory when asked to document project files.",
        "LICENSE": "MIT",
        "ENVIRONMENT_REQUIREMENTS": "Requires a local file inventory.",
        "AUTHOR_OR_TEAM": "Example",
        "SPACE_SEPARATED_TOOLS": "Read",
        "TITLE": "Document local project files",
        "OUTCOME": "Summarize the project inventory.",
        "APPLICABLE_REQUESTS": "Use when asked to list project files.",
        "REQUIRED_INPUTS": "A project directory.",
        "FIRST_ACTION": "Identify the project root.",
        "NEXT_ACTION": "Inventory the files.",
        "RESULT_REPORT": "Report the inventory.",
        "VALIDATION_AND_FAILURES": "Report unavailable directories.",
    }
    english_skill = (templates / "SKILL.md.tmpl").read_text(encoding="utf-8")
    russian_skill = (templates / "SKILL.ru.md.tmpl").read_text(encoding="utf-8")
    assert set(markers.findall(english_skill)) == values.keys()
    assert set(markers.findall(russian_skill)) == values.keys()
    rendered = markers.sub(lambda marker: values[marker[1]], english_skill)
    (new_skill / "SKILL.md").write_bytes(rendered.encode())
    russian = (templates / "CHANGELOG.md.tmpl").read_text(encoding="utf-8")
    english = (templates / "CHANGELOG_EN.md.tmpl").read_text(encoding="utf-8")
    assert markers.findall(russian) == markers.findall(english) == ["FIRST_CAPABILITY"]
    write_changelog_pair(
        new_skill,
        markers.sub("Инвентаризация файлов.", russian),
        markers.sub("Inventory files.", english.split("\n", 1)[1]),
    )
    assert [skill.name for skill in load_catalog(tmp_path)] == [new_skill.name]
