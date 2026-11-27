"""Build deterministic local artifacts for the canonical skill catalog."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from tools.skill_archive import (
    MANIFEST_SCHEMA_VERSION,
    write_catalog_archive,
    write_checksums,
    write_json,
)
from tools.validate_skills import load_catalog

ARTIFACT_TYPE = "local-catalog-build"
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)


@dataclass(frozen=True)
class CatalogBuildAssets:
    """Paths emitted by one local catalog build."""

    archive: Path
    manifest: Path
    checksums: Path


def build_catalog_assets(catalog: Path, output_directory: Path) -> CatalogBuildAssets:
    """Build a catalog bundle without relying on Git source metadata."""
    skills = load_catalog(catalog)
    output_directory.mkdir(parents=True, exist_ok=True)
    archive = output_directory / "ai-skills-catalog.zip"
    manifest = output_directory / "ai-skills-catalog-manifest.json"
    checksums = output_directory / "SHA256SUMS"

    entries, content_digest = write_catalog_archive(skills, archive, ZIP_TIMESTAMP)
    write_json(
        manifest,
        {
            "artifact_type": ARTIFACT_TYPE,
            "schema_version": MANIFEST_SCHEMA_VERSION,
            "catalog_content_sha256": content_digest,
            "skills": entries,
        },
    )
    write_checksums(checksums, (archive, manifest))
    return CatalogBuildAssets(archive=archive, manifest=manifest, checksums=checksums)


def main(argv: list[str] | None = None) -> int:
    """Build local catalog artifacts and return a conventional process status."""
    parser = argparse.ArgumentParser(description="Build local ai-skills catalog artifacts.")
    parser.add_argument("--catalog", type=Path, default=Path("src/skills"))
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args(argv)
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
