"""Build deterministic local artifacts for the canonical skill catalog."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

from tools.build_release import hash_skill_contents, parse_frontmatter, sha256_file, skill_files
from tools.validate_skills import validate_catalog

ARTIFACT_TYPE = "local-catalog-build"
MANIFEST_SCHEMA_VERSION = 1
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)


@dataclass(frozen=True)
class CatalogBuildAssets:
    """Paths and metadata emitted by one local catalog build."""

    archive: Path
    manifest: Path
    checksums: Path


def build_catalog_assets(catalog: Path, output_directory: Path) -> CatalogBuildAssets:
    """Build a catalog bundle without relying on Git source metadata."""
    errors = validate_catalog(catalog)
    if errors:
        raise ValueError("cannot package an invalid skill catalog:\n- " + "\n- ".join(errors))

    output_directory.mkdir(parents=True, exist_ok=True)
    archive = output_directory / "ai-skills-catalog.zip"
    manifest = output_directory / "ai-skills-catalog-manifest.json"
    checksums = output_directory / "SHA256SUMS"

    write_catalog_archive(catalog, archive)
    write_json(manifest, build_manifest(catalog))
    write_checksums(checksums, (archive, manifest))
    return CatalogBuildAssets(archive=archive, manifest=manifest, checksums=checksums)


def build_manifest(catalog: Path) -> dict[str, object]:
    """Describe the catalog solely by its current, hashed contents."""
    skills = []
    for skill_directory in skill_directories(catalog):
        frontmatter = parse_frontmatter(
            (skill_directory / "SKILL.md").read_text(encoding="utf-8"),
            skill_directory / "SKILL.md",
        )
        metadata = frontmatter["metadata"]
        assert isinstance(metadata, dict)
        skills.append(
            {
                "name": frontmatter["name"],
                "version": metadata["version"],
                "description": frontmatter["description"],
                "content_sha256": hash_skill_contents(skill_directory),
            },
        )
    return {
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "catalog_content_sha256": hash_catalog_contents(catalog),
        "skills": skills,
    }


def skill_directories(catalog: Path) -> list[Path]:
    """Return visible skill directories in portable archive order."""
    return [
        path
        for path in sorted(catalog.iterdir(), key=lambda item: item.name)
        if path.is_dir() and not path.name.startswith(".")
    ]


def hash_catalog_contents(catalog: Path) -> str:
    """Hash every archived path and byte sequence without filesystem metadata."""
    digest = hashlib.sha256()
    for skill_directory in skill_directories(catalog):
        for file_path in skill_files(skill_directory):
            relative_path = file_path.relative_to(catalog).as_posix()
            digest.update(relative_path.encode("utf-8"))
            digest.update(b"\0")
            with file_path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(64 * 1024), b""):
                    digest.update(chunk)
            digest.update(b"\0")
    return digest.hexdigest()


def write_catalog_archive(catalog: Path, archive: Path) -> None:
    """Write a deterministic ZIP containing the canonical skill directories."""
    with zipfile.ZipFile(
        archive,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
        strict_timestamps=True,
    ) as package:
        for skill_directory in skill_directories(catalog):
            for file_path in skill_files(skill_directory):
                archive_path = Path("skills") / file_path.relative_to(catalog)
                entry = zipfile.ZipInfo(archive_path.as_posix(), date_time=ZIP_TIMESTAMP)
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                package.writestr(
                    entry,
                    file_path.read_bytes(),
                    compress_type=zipfile.ZIP_DEFLATED,
                    compresslevel=9,
                )


def write_json(path: Path, payload: dict[str, object]) -> None:
    """Write stable JSON without generated timestamps or host-specific newlines."""
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def write_checksums(path: Path, assets: tuple[Path, Path]) -> None:
    """Write GNU-style SHA-256 records for the portable catalog artifacts."""
    records = [f"{sha256_file(asset)}  {asset.name}" for asset in assets]
    path.write_text("\n".join(records) + "\n", encoding="utf-8", newline="\n")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse local artifact paths without consulting Git state."""
    parser = argparse.ArgumentParser(description="Build local AiSkills catalog artifacts.")
    parser.add_argument("--catalog", type=Path, default=Path("src/skills"))
    parser.add_argument("--output-dir", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Build local catalog artifacts and return a conventional process status."""
    args = parse_args(argv)
    try:
        assets = build_catalog_assets(args.catalog, args.output_dir)
    except (OSError, ValueError) as error:
        print(f"Catalog build failed: {error}", file=sys.stderr)
        return 1
    for asset in (assets.archive, assets.manifest, assets.checksums):
        print(f"Built local catalog artifact: {asset.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
