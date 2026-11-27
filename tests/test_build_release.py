import hashlib
import json
import zipfile
from pathlib import Path

import pytest
from changelog_fixtures import write_skill_changelogs

from tools.build_catalog import build_catalog_assets
from tools.build_release import build_release_assets
from tools.skill_archive import MANIFEST_SCHEMA_VERSION, sha256_file

TIMESTAMP = 1788383973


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


def test_build_release_assets_are_deterministic_and_complete(tmp_path: Path) -> None:
    catalog = build_fixture_catalog(tmp_path)
    first = build_release_assets(catalog, tmp_path / "first", "v1.2.3", TIMESTAMP)
    second = build_release_assets(catalog, tmp_path / "second", "v1.2.3", TIMESTAMP)

    assert first.catalog_version == "1.2.3"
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
        assert all(entry.date_time == (2026, 9, 2, 21, 19, 32) for entry in package.infolist())
        assert all(
            entry.create_system == 3 and entry.external_attr >> 16 == 0o100644
            for entry in package.infolist()
        )
        skill_digests = {"alpha": hashlib.sha256(), "beta": hashlib.sha256()}
        for path in package.namelist():
            _, skill, relative = path.split("/", 2)
            name = relative.encode("utf-8")
            skill_digests[skill].update(len(name).to_bytes(8, "big") + name)
            skill_digests[skill].update(hashlib.sha256(package.read(path)).digest())

    manifest = json.loads(first.manifest.read_text(encoding="utf-8"))
    assert manifest == {
        "catalog_version": "1.2.3",
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "skills": [
            {
                "content_sha256": skill_digests["alpha"].hexdigest(),
                "description": "Alpha skill.",
                "name": "alpha",
                "version": "1.0.0",
            },
            {
                "content_sha256": skill_digests["beta"].hexdigest(),
                "description": "Beta skill.",
                "name": "beta",
                "version": "2.1.0-rc.1+build.7",
            },
        ],
        "tag": "v1.2.3",
    }

    assert first.checksums.read_text(encoding="utf-8").splitlines() == [
        f"{sha256_file(first.archive)}  {first.archive.name}",
        f"{sha256_file(first.manifest)}  {first.manifest.name}",
    ]


@pytest.mark.parametrize(
    ("tag", "timestamp", "error"),
    [
        ("1.0.0", TIMESTAMP, "vX.Y.Z"),
        ("v01.0.0", TIMESTAMP, "vX.Y.Z"),
        ("v1.0.0", 0, "ZIP format"),
    ],
)
def test_build_release_assets_reject_invalid_source_identifiers(
    tmp_path: Path,
    tag: str,
    timestamp: int,
    error: str,
) -> None:
    with pytest.raises(ValueError, match=error):
        build_release_assets(
            build_fixture_catalog(tmp_path),
            tmp_path / "release",
            tag,
            timestamp,
        )


def test_build_release_assets_reject_invalid_catalog(tmp_path: Path) -> None:
    catalog = tmp_path / "catalog"
    write_skill(catalog, "invalid", "1.0", "Invalid version.")

    with pytest.raises(ValueError, match="cannot package an invalid skill catalog"):
        build_release_assets(catalog, tmp_path / "release", "v1.0.0", TIMESTAMP)


def test_build_release_normalizes_build_metadata_only_in_asset_names(tmp_path: Path) -> None:
    tag = "v1.2.3-rc.2+build.5"
    assets = build_release_assets(
        build_fixture_catalog(tmp_path),
        tmp_path / "release",
        tag,
        TIMESTAMP,
    )
    assert assets.archive.name == "ai-skills-v1.2.3-rc.2_build.5.zip"
    assert assets.manifest.name == "ai-skills-v1.2.3-rc.2_build.5-manifest.json"
    manifest = json.loads(assets.manifest.read_text(encoding="utf-8"))
    assert manifest["tag"] == tag
    assert manifest["catalog_version"] == tag[1:]


def test_build_release_assets_reject_empty_catalog(tmp_path: Path) -> None:
    catalog = tmp_path / "catalog"
    catalog.mkdir()
    with pytest.raises(ValueError, match="at least one skill"):
        build_release_assets(catalog, tmp_path / "release", "v1.0.0", TIMESTAMP)


def test_local_and_release_assets_reject_a_changelog_for_another_version(tmp_path: Path) -> None:
    catalog = tmp_path / "catalog"
    skill = write_skill(catalog, "alpha", "1.0.0", "Alpha skill.")
    write_skill_changelogs(skill, "0.9.9")
    with pytest.raises(ValueError, match="entries for version 1.0.0"):
        build_catalog_assets(catalog, tmp_path / "snapshot")
    with pytest.raises(ValueError, match="entries for version 1.0.0"):
        build_release_assets(catalog, tmp_path / "release", "v1.0.0", TIMESTAMP)


@pytest.mark.parametrize("filename", [".env", "__pycache__/helper.pyc", "helper.pyc"])
def test_local_and_release_zip_reject_config_and_cache_files(tmp_path: Path, filename: str) -> None:
    catalog = build_fixture_catalog(tmp_path)
    local_file = catalog / "alpha" / filename
    local_file.parent.mkdir(exist_ok=True)
    local_file.write_bytes(b"synthetic local file")

    snapshot, release = tmp_path / "snapshot", tmp_path / "release"
    with pytest.raises(ValueError, match="local configuration or cache"):
        build_catalog_assets(catalog, snapshot)
    with pytest.raises(ValueError, match="local configuration or cache"):
        build_release_assets(catalog, release, "v1.0.0", TIMESTAMP)
    assert not snapshot.exists()
    assert not release.exists()
