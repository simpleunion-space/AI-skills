import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urljoin

import pytest
from changelog_fixtures import write_skill_changelogs

from tools import build_site as site_builder
from tools.build_site import build_site, parse_args
from tools.check_translations import english_path_for, source_hash
from tools.site.changelog_markup import render_skill_changelog

CHECKOUT = Path(__file__).resolve().parents[1]


def copy_source_tree(root: Path) -> Path:
    shutil.copytree(CHECKOUT / "docs", root / "docs")
    shutil.copytree(CHECKOUT / "src/skills", root / "src/skills")
    for name in ("CHANGELOG.md", "CHANGELOG_EN.md"):
        shutil.copyfile(CHECKOUT / name, root / name)
    return root


def write_document_pair(root: Path, path: str, russian: str, english: str | None = None) -> None:
    source = root / "docs" / path
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text(russian, encoding="utf-8")
    source.with_stem(f"{source.stem}_EN").write_text(
        f"<!-- source-sha256: {source_hash(source)} -->\n\n"
        + (russian if english is None else english),
        encoding="utf-8",
    )


def assert_language_switch(
    html: str, current_path: str, english_path: str, russian_path: str
) -> None:
    preview_url = "http://localhost:8000/prefix/ai-skills/"
    for language, target in (("en", english_path), ("ru", russian_path)):
        switch = re.search(rf'<a href="([^"]*)" hreflang="{language}"', html)
        assert switch, language
        assert urljoin(preview_url + current_path, switch[1]) == preview_url + target


@pytest.mark.parametrize(
    ("platform", "site_url", "source_prefix"),
    [
        (
            "github",
            "https://simpleunion-space.github.io/ai-skills/",
            "https://github.com/simpleunion-space/ai-skills/blob/master/",
        ),
        (
            "gitverse",
            "https://simpleunion-space.gitverse.site/ai-skills/",
            "https://gitverse.ru/simpleunion-space/ai-skills/content/master/",
        ),
    ],
)
def test_build_site_creates_a_bilingual_deployable_catalog(
    tmp_path: Path,
    platform: str,
    site_url: str,
    source_prefix: str,
) -> None:
    output_dir = tmp_path / "pages-artifact"

    build_site(output_dir, platform=platform)

    for language in ("", "ru/"):
        home = (output_dir / language / "index.html").read_text(encoding="utf-8")
        assert re.search(r"<title>(?:[^<]+ - )?ai-skills</title>", home)
        assert not any(url in home for url in ("fonts.googleapis.com", "fonts.gstatic.com"))
        assert f'<html lang="{"ru" if language else "en"}"' in home
        assert f'<link rel="canonical" href="{site_url}{language}">' in home
        assert_language_switch(home, language, "", "ru/")
        assert (output_dir / language / "skills" / "index.html").is_file()

        skill_page = output_dir / language / "skills" / "create-repository" / "index.html"
        contents = skill_page.read_text(encoding="utf-8")
        assert "<code>1.0.0</code>" in contents
        assert f'href="{source_prefix}src/skills/create-repository/SKILL.md"' in contents
        assert f'href="{source_prefix}src/skills/create-repository/CHANGELOG.md"' in contents
        assert f'href="{source_prefix}src/skills/create-repository/CHANGELOG_EN.md"' in contents
        russian_entry = "Выбор и подтверждение любого из 20 профилей"
        english_entry = "Select and confirm any of the 20 SimpleUnion project profiles"
        expected, other = (
            (russian_entry, english_entry) if language else (english_entry, russian_entry)
        )
        assert expected in contents
        assert other not in contents
        assert "source-sha256" not in contents
        assert "<code>templates.json</code>" in contents
        assert ('<span lang="en">' in contents) == bool(language)
        assert_language_switch(
            contents,
            f"{language}skills/create-repository/",
            "skills/create-repository/",
            "ru/skills/create-repository/",
        )
        for code, prefix in (("en", ""), ("ru", "ru/")):
            target = f"{site_url}{prefix}skills/create-repository/"
            alternate = rf'<link\s+rel="alternate"\s+href="{target}"\s+hreflang="{code}"'
            assert re.search(alternate, contents)

        template_root = output_dir / language / "docs" / "issue-templates"
        for template in ("Bug", "Feature"):
            assert (template_root / template / "index.html").is_file()

    changelog = (output_dir / "CHANGELOG_EN" / "index.html").read_text(encoding="utf-8")
    assert f'href="{site_url}ru/CHANGELOG/"' in changelog
    assert ">Repository<" in changelog
    russian_changelog = (output_dir / "ru" / "CHANGELOG" / "index.html").read_text(encoding="utf-8")
    assert "Изменения репозитория" in russian_changelog

    russian_docs = (output_dir / "ru" / "docs" / "installation" / "index.html").read_text(
        encoding="utf-8",
    )
    assert '<html lang="ru"' in russian_docs
    assert f'href="{site_url}docs/installation_EN/"' in russian_docs
    assert_language_switch(
        russian_docs, "ru/docs/installation/", "docs/installation_EN/", "ru/docs/installation/"
    )
    index = json.loads((output_dir / "search" / "search_index.json").read_text(encoding="utf-8"))
    assert index["config"]["lang"] == ["en", "ru"]
    assert not (output_dir / "skills" / "create-repository.md").exists()


def test_build_site_cli_defaults_to_github() -> None:
    assert parse_args(["--output-dir", "site"]).platform == "github"


def test_build_site_refuses_to_overwrite_an_artifact(tmp_path: Path) -> None:
    output_dir = tmp_path / "pages-artifact"
    output_dir.mkdir()
    (output_dir / "keep.txt").write_text("preserve", encoding="utf-8")

    with pytest.raises(ValueError, match="must be empty"):
        build_site(output_dir)

    assert (output_dir / "keep.txt").read_text(encoding="utf-8") == "preserve"


def test_site_can_list_another_skill_and_escapes_catalog_content(tmp_path: Path) -> None:
    root = copy_source_tree(tmp_path / "source")
    skills_root = root / "src/skills"
    skill = skills_root / "calendar-summary"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        """---
name: calendar-summary
description: 'Summarize [notes](javascript:alert(1)) <script>example()</script>.'
metadata:
  version: "2.3.4"
---

# Calendar summary

Summarize the calendar notes.
""",
        encoding="utf-8",
    )
    write_skill_changelogs(skill, "2.3.4")
    destination = tmp_path / "site"

    build_site(destination, source_root=root)

    for path in ("skills/index.html", "skills/calendar-summary/index.html"):
        page = (destination / path).read_text(encoding="utf-8")
        assert "calendar-summary" in page
        assert "<code>2.3.4</code>" in page
        assert 'href="javascript:' not in page
        assert "<script>example()</script>" not in page
        assert "notes" in page and "example" in page


def test_pages_refuses_invalid_translations_before_building(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        site_builder, "validate_translations", lambda _root, **_kwargs: ["stale translation"]
    )
    destination = tmp_path / "site"

    with pytest.raises(ValueError, match="stale translation"):
        build_site(destination)

    assert not destination.exists()


def test_pages_refuses_invalid_catalog_before_building(tmp_path: Path) -> None:
    root = copy_source_tree(tmp_path / "source")
    skills_root = root / "src/skills"
    (skills_root / "index").mkdir(parents=True)
    destination = tmp_path / "site"

    with pytest.raises(ValueError, match="index"):
        build_site(destination, source_root=root)

    assert not destination.exists()


@pytest.mark.parametrize("platform", ["github", "gitverse"])
def test_site_publishes_only_linked_attachments(tmp_path: Path, platform: str) -> None:
    root = copy_source_tree(tmp_path / "source")
    documents = root / "docs"
    resources = documents / "assets"
    resources.mkdir(exist_ok=True)
    (resources / "data.txt").write_bytes(b"demo attachment")
    # Copies bytes from regular files without decoding or transforming images.
    (resources / "preview.png").write_bytes(b"demo image bytes")
    (resources / "english-only.txt").write_bytes(b"English attachment")
    (resources / "draft.txt").write_bytes(b"unlinked")
    (resources / ".env.diagnostic.txt").write_bytes(b"synthetic environment file")
    links = (
        "![Preview](assets/preview.png)\n\n[Download][data]\n\n"
        "[data]: assets/data.txt?version=1\n\n"
        "```markdown\n[Example](assets/draft.txt)\n```\n\n"
    )
    write_document_pair(
        root,
        "resources.md",
        f"# Ресурсы\n\n{links}",
        f"# Resources\n\n{links}[English attachment](assets/english-only.txt)\n",
    )

    destination = tmp_path / "site"
    build_site(destination, platform=platform, source_root=root)

    for prefix, page in (("docs", "resources_EN"), ("ru/docs", "resources")):
        contents = (destination / prefix / page / "index.html").read_text(encoding="utf-8")
        assert 'src="../assets/preview.png"' in contents
        assert 'href="../assets/data.txt?version=1"' in contents
        assert (destination / prefix / "assets" / "preview.png").read_bytes() == b"demo image bytes"
        assert (destination / prefix / "assets" / "data.txt").read_bytes() == b"demo attachment"
        assert not (destination / prefix / "assets" / "draft.txt").exists()
        assert not (destination / prefix / "assets" / ".env.diagnostic.txt").exists()
    assert (destination / "docs/assets/english-only.txt").is_file()
    assert not (destination / "ru/docs/assets/english-only.txt").exists()


@pytest.mark.parametrize("platform", ["github", "gitverse"])
def test_pages_rejects_broken_hrefs_in_both_languages(
    tmp_path: Path, platform: str, capfd: pytest.CaptureFixture[str]
) -> None:
    root = copy_source_tree(tmp_path / "source")
    write_document_pair(root, "welcome.md", "# Welcome\n\n## Details\n")
    write_document_pair(
        root,
        "test-links.md",
        "# Links\n\n[Valid](welcome.md#details)\n\n[Broken](#missing-russian)\n",
        "# Links\n\n[Valid](welcome_EN.md#details)\n\n[Broken](welcome_EN.md#missing-english)\n",
    )
    with pytest.raises(subprocess.CalledProcessError):
        build_site(tmp_path / "site", platform=platform, source_root=root)
    diagnostic = capfd.readouterr().err
    assert "missing-russian" in diagnostic
    assert "missing-english" in diagnostic
    assert "welcome.md#details" not in diagnostic
    assert "welcome_EN.md#details" not in diagnostic


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("topic.md", "topic/index.md"),
        ("topic/README.md", "topic/index.md"),
        ("TOPIC.md", "topic.md"),
    ],
)
def test_pages_rejects_colliding_output_routes(tmp_path: Path, first: str, second: str) -> None:
    root = copy_source_tree(tmp_path / "source")
    write_document_pair(root, first, "# First\n")
    write_document_pair(root, second, "# Second\n")

    with pytest.raises(ValueError, match="Conflicting Pages route") as error:
        build_site(tmp_path / "site", source_root=root)
    diagnostic = str(error.value)
    for path in (first, second):
        assert path in diagnostic or english_path_for(Path(path)).as_posix() in diagnostic


def test_pages_rejects_attachment_conflicting_with_route(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    root = copy_source_tree(tmp_path / "source")
    (root / "docs/example.zip").write_bytes(b"synthetic archive")
    write_document_pair(root, "example.zip.md", "# Example documentation\n")
    write_document_pair(root, "linked.md", "# Linked\n\n[Download](example.zip)\n")

    with pytest.raises(subprocess.CalledProcessError):
        build_site(tmp_path / "site", source_root=root)
    assert "Conflicting Pages paths" in capfd.readouterr().err


def test_pages_rejects_links_to_local_config(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    root = copy_source_tree(tmp_path / "source")
    (root / "docs/.env.diagnostic.txt").write_text("synthetic", encoding="utf-8")
    write_document_pair(root, "linked.md", "# Linked\n\n[Local file](.env.diagnostic.txt)\n")

    destination = tmp_path / "site"
    with pytest.raises(subprocess.CalledProcessError):
        build_site(destination, source_root=root)
    assert ".env.diagnostic.txt" in capfd.readouterr().err
    assert not any(destination.rglob(".env.diagnostic.txt"))


def test_skill_changelog_preserves_markdown_and_escapes_raw_html(tmp_path: Path) -> None:
    changelog = tmp_path / "CHANGELOG_EN.md"
    changelog.write_text(
        "# Changelog\n\n## 1.0.0\n\n### Added\n\n"
        "- Added `example` and [the guide][guide].\n"
        "    - A nested entry.\n\n"
        "        ```text\n"
        "        Nested example\n"
        "        ```\n\n"
        "[guide]: references/guide.md#setup\n\n"
        "```text\n# Code comment\n```\n\n"
        "<script>demo()</script>\n\n"
        "[Unsupported link](file:///demo.txt)\n",
        encoding="utf-8",
    )
    contents = render_skill_changelog(
        changelog, lambda path, _raw: f"https://example.test/skill/{path}"
    )

    assert "<h1>" not in contents
    assert 'id="changelog-100">1.0.0</h3>' in contents
    assert "<code>example</code>" in contents
    assert 'href="https://example.test/skill/references/guide.md#setup"' in contents
    assert re.search(
        r"<li>.*?Added.*?<ul>.*?<li>.*?A nested entry\..*?<pre>.*?Nested example",
        contents,
        re.DOTALL,
    )
    assert "<pre>" in contents
    assert "# Code comment" in contents
    assert "&lt;script&gt;demo()&lt;/script&gt;" in contents
    assert 'href="file:' not in contents
