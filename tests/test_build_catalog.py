import json
import zipfile
from pathlib import Path

from tools.build_catalog import (
    ARTIFACT_TYPE,
    MANIFEST_SCHEMA_VERSION,
    build_catalog_assets,
    hash_catalog_contents,
)
from tools.build_release import hash_skill_contents, sha256_file


def write_skill(catalog: Path, name: str, version: str, description: str) -> Path:
    skill_directory = catalog / name
    skill_directory.mkdir(parents=True)
    skill_directory.joinpath("SKILL.md").write_text(
        "---\n"
        f"name: {name}\n"
        f"description: {description}\n"
        "metadata:\n"
        f'  version: "{version}"\n'
        "---\n\n"
        "# Instructions\n",
        encoding="utf-8",
    )
    return skill_directory


def build_fixture_catalog(tmp_path: Path) -> Path:
    catalog = tmp_path / "catalog"
    alpha = write_skill(catalog, "alpha", "1.0.0", "Alpha skill.")
    alpha.joinpath("references").mkdir()
    alpha.joinpath("references", "guide.md").write_text("Alpha guide.\n", encoding="utf-8")
    write_skill(catalog, "beta", "2.1.0-rc.1+build.7", "Beta skill.")
    return catalog


def test_local_catalog_assets_are_deterministic_and_do_not_need_git(tmp_path: Path) -> None:
    catalog = build_fixture_catalog(tmp_path)
    first = build_catalog_assets(catalog, tmp_path / "first")
    second = build_catalog_assets(catalog, tmp_path / "second")

    assert first.archive.read_bytes() == second.archive.read_bytes()
    assert first.manifest.read_bytes() == second.manifest.read_bytes()
    assert first.checksums.read_bytes() == second.checksums.read_bytes()

    manifest = json.loads(first.manifest.read_text(encoding="utf-8"))
    assert manifest == {
        "artifact_type": ARTIFACT_TYPE,
        "catalog_content_sha256": hash_catalog_contents(catalog),
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "skills": [
            {
                "content_sha256": hash_skill_contents(catalog / "alpha"),
                "description": "Alpha skill.",
                "name": "alpha",
                "version": "1.0.0",
            },
            {
                "content_sha256": hash_skill_contents(catalog / "beta"),
                "description": "Beta skill.",
                "name": "beta",
                "version": "2.1.0-rc.1+build.7",
            },
        ],
    }
    assert "commit" not in manifest
    assert "tag" not in manifest

    with zipfile.ZipFile(first.archive) as package:
        assert package.namelist() == [
            "skills/alpha/SKILL.md",
            "skills/alpha/references/guide.md",
            "skills/beta/SKILL.md",
        ]
        assert all(entry.date_time == (1980, 1, 1, 0, 0, 0) for entry in package.infolist())

    assert first.checksums.read_text(encoding="utf-8").splitlines() == [
        f"{sha256_file(first.archive)}  {first.archive.name}",
        f"{sha256_file(first.manifest)}  {first.manifest.name}",
    ]


def test_local_catalog_content_hash_changes_with_skill_content(tmp_path: Path) -> None:
    catalog = build_fixture_catalog(tmp_path)
    before = build_catalog_assets(catalog, tmp_path / "before")
    guide = catalog / "alpha" / "references" / "guide.md"
    guide.write_text("Changed guide.\n", encoding="utf-8")
    after = build_catalog_assets(catalog, tmp_path / "after")

    before_manifest = json.loads(before.manifest.read_text(encoding="utf-8"))
    after_manifest = json.loads(after.manifest.read_text(encoding="utf-8"))
    assert before_manifest["catalog_content_sha256"] != after_manifest["catalog_content_sha256"]
    assert before.archive.read_bytes() != after.archive.read_bytes()
