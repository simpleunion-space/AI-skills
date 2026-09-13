import json
import zipfile
from pathlib import Path

import pytest

from tools.build_release import (
    MANIFEST_SCHEMA_VERSION,
    build_release_assets,
    hash_skill_contents,
    sha256_file,
)

COMMIT = "d97248c4002a39e97f06d09be8a636da571d2c13"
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
    first = build_release_assets(catalog, tmp_path / "first", "v1.2.3", COMMIT, TIMESTAMP)
    second = build_release_assets(catalog, tmp_path / "second", "v1.2.3", COMMIT, TIMESTAMP)

    assert first.catalog_version == "1.2.3"
    assert first.archive.read_bytes() == second.archive.read_bytes()
    assert first.manifest.read_bytes() == second.manifest.read_bytes()
    assert first.checksums.read_bytes() == second.checksums.read_bytes()

    manifest = json.loads(first.manifest.read_text(encoding="utf-8"))
    assert manifest == {
        "catalog_version": "1.2.3",
        "commit": COMMIT,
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
        "tag": "v1.2.3",
    }

    with zipfile.ZipFile(first.archive) as package:
        assert package.namelist() == [
            "skills/alpha/SKILL.md",
            "skills/alpha/references/guide.md",
            "skills/beta/SKILL.md",
        ]
        assert all(entry.date_time == (2026, 9, 2, 21, 19, 32) for entry in package.infolist())

    assert first.checksums.read_text(encoding="utf-8").splitlines() == [
        f"{sha256_file(first.archive)}  {first.archive.name}",
        f"{sha256_file(first.manifest)}  {first.manifest.name}",
    ]


@pytest.mark.parametrize(
    ("tag", "commit", "timestamp", "error"),
    [
        ("1.0.0", COMMIT, TIMESTAMP, "vX.Y.Z"),
        ("v01.0.0", COMMIT, TIMESTAMP, "vX.Y.Z"),
        ("v1.0.0", "not-a-commit", TIMESTAMP, "Git object ID"),
        ("v1.0.0", COMMIT, 0, "ZIP format"),
    ],
)
def test_build_release_assets_reject_invalid_source_identifiers(
    tmp_path: Path,
    tag: str,
    commit: str,
    timestamp: int,
    error: str,
) -> None:
    with pytest.raises(ValueError, match=error):
        build_release_assets(
            build_fixture_catalog(tmp_path),
            tmp_path / "release",
            tag,
            commit,
            timestamp,
        )


def test_build_release_assets_reject_invalid_catalog(tmp_path: Path) -> None:
    catalog = tmp_path / "catalog"
    write_skill(catalog, "invalid", "1.0", "Invalid version.")

    with pytest.raises(ValueError, match="cannot package an invalid skill catalog"):
        build_release_assets(catalog, tmp_path / "release", "v1.0.0", COMMIT, TIMESTAMP)
