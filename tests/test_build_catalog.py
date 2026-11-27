import hashlib
import json
import zipfile
from pathlib import Path

from changelog_fixtures import write_skill_changelogs

from tools.build_catalog import (
    ARTIFACT_TYPE,
    MANIFEST_SCHEMA_VERSION,
    build_catalog_assets,
)
from tools.skill_archive import sha256_file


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
    write_skill_changelogs(skill_directory, version)
    return skill_directory


def build_fixture_catalog(tmp_path: Path) -> Path:
    catalog = tmp_path / "catalog"
    alpha = write_skill(catalog, "alpha", "1.0.0", "Alpha skill.")
    alpha.joinpath("references").mkdir()
    alpha.joinpath("references", "guide.md").write_text("Alpha guide.\n", encoding="utf-8")
    write_skill(catalog, "beta", "2.1.0-rc.1+build.7", "Beta skill.")
    return catalog


def archived_digest(package: zipfile.ZipFile, prefix: str) -> str:
    digest = hashlib.sha256()
    for path in package.namelist():
        if path.startswith(prefix):
            name = path.removeprefix(prefix).encode("utf-8")
            digest.update(len(name).to_bytes(8, "big") + name)
            digest.update(hashlib.sha256(package.read(path)).digest())
    return digest.hexdigest()


def test_local_catalog_assets_are_deterministic_and_do_not_need_git(tmp_path: Path) -> None:
    catalog = build_fixture_catalog(tmp_path)
    first = build_catalog_assets(catalog, tmp_path / "first")
    second = build_catalog_assets(catalog, tmp_path / "second")

    assert first.archive.read_bytes() == second.archive.read_bytes()
    assert first.manifest.read_bytes() == second.manifest.read_bytes()
    assert first.checksums.read_bytes() == second.checksums.read_bytes()

    with zipfile.ZipFile(first.archive) as package:
        assert package.namelist() == [
            "skills/alpha/CHANGELOG.md",
            "skills/alpha/CHANGELOG_EN.md",
            "skills/alpha/SKILL.md",
            "skills/alpha/references/guide.md",
            "skills/beta/CHANGELOG.md",
            "skills/beta/CHANGELOG_EN.md",
            "skills/beta/SKILL.md",
        ]
        assert all(entry.date_time == (1980, 1, 1, 0, 0, 0) for entry in package.infolist())
        assert all(
            entry.create_system == 3 and entry.external_attr >> 16 == 0o100644
            for entry in package.infolist()
        )
        catalog_hash = archived_digest(package, "skills/")
        alpha_hash = archived_digest(package, "skills/alpha/")
        beta_hash = archived_digest(package, "skills/beta/")

    manifest = json.loads(first.manifest.read_text(encoding="utf-8"))
    assert manifest == {
        "artifact_type": ARTIFACT_TYPE,
        "catalog_content_sha256": catalog_hash,
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "skills": [
            {
                "content_sha256": alpha_hash,
                "description": "Alpha skill.",
                "name": "alpha",
                "version": "1.0.0",
            },
            {
                "content_sha256": beta_hash,
                "description": "Beta skill.",
                "name": "beta",
                "version": "2.1.0-rc.1+build.7",
            },
        ],
    }
    assert "commit" not in manifest
    assert "tag" not in manifest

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


def test_local_catalog_hash_distinguishes_binary_file_boundaries(tmp_path: Path) -> None:
    catalog = tmp_path / "catalog"
    skill = write_skill(catalog, "alpha", "1.0.0", "Alpha skill.")
    (skill / "a").write_bytes(b"content")
    (skill / "b").write_bytes(b"next")
    first = build_catalog_assets(catalog, tmp_path / "before")

    (skill / "a").write_bytes(b"content\0alpha/b\0next")
    (skill / "b").unlink()
    second = build_catalog_assets(catalog, tmp_path / "after")

    before = json.loads(first.manifest.read_text(encoding="utf-8"))
    after = json.loads(second.manifest.read_text(encoding="utf-8"))
    assert before["catalog_content_sha256"] != after["catalog_content_sha256"]


def test_empty_catalog_can_be_built_locally(tmp_path: Path) -> None:
    catalog = tmp_path / "catalog"
    catalog.mkdir()
    (catalog / ".gitkeep").touch()
    assets = build_catalog_assets(catalog, tmp_path / "snapshot")

    manifest = json.loads(assets.manifest.read_text(encoding="utf-8"))
    assert manifest["skills"] == []
    assert manifest["catalog_content_sha256"] == hashlib.sha256(b"").hexdigest()
    with zipfile.ZipFile(assets.archive) as package:
        assert package.namelist() == []
