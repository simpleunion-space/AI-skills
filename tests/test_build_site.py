from pathlib import Path

import pytest
import yaml

from tools.build_site import REPOSITORY_URL, build_site

PROJECT_ROOT = Path(__file__).parent.parent


def test_material_configuration_has_project_scoped_language_links() -> None:
    config = yaml.safe_load(
        (PROJECT_ROOT / "tools" / "site" / "mkdocs.yaml").read_text(encoding="utf-8"),
    )

    assert config["theme"]["name"] == "material"
    assert config["extra"]["alternate"] == [
        {"name": "English", "link": "/AiSkills/", "lang": "en"},
        {"name": "Русский", "link": "/AiSkills/ru/", "lang": "ru"},
    ]


def test_build_site_creates_a_bilingual_deployable_catalog(tmp_path: Path) -> None:
    output_dir = tmp_path / "pages-artifact"

    build_site(output_dir)

    assert (output_dir / "index.html").is_file()
    assert (output_dir / "ru" / "index.html").is_file()
    assert (output_dir / "skills" / "index.html").is_file()
    assert (output_dir / "ru" / "skills" / "index.html").is_file()
    skill_page = output_dir / "skills" / "create-repository" / "index.html"
    assert skill_page.is_file()
    contents = skill_page.read_text(encoding="utf-8")
    assert "1.1.0" in contents
    assert f"{REPOSITORY_URL}/blob/master/src/skills/create-repository/SKILL.md" in contents
    assert not (output_dir / "skills" / "create-repository.md").exists()


def test_build_site_refuses_to_overwrite_an_artifact(tmp_path: Path) -> None:
    output_dir = tmp_path / "pages-artifact"
    output_dir.mkdir()
    (output_dir / "keep.txt").write_text("preserve", encoding="utf-8")

    with pytest.raises(ValueError, match="must be empty"):
        build_site(output_dir)

    assert (output_dir / "keep.txt").read_text(encoding="utf-8") == "preserve"
