"""Build deterministic release assets for the canonical skill catalog."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from tools import release_contract
from tools.release_contract import release_asset_names, require_release_tag
from tools.skill_archive import (
    MANIFEST_SCHEMA_VERSION,
    write_catalog_archive,
    write_checksums,
    write_json,
)
from tools.validate_skills import load_catalog


@dataclass(frozen=True)
class ReleaseAssets:
    """Paths and metadata emitted for one catalog release."""

    archive: Path
    manifest: Path
    checksums: Path
    catalog_version: str


def build_release_assets(
    catalog: Path,
    output_directory: Path,
    tag: str,
    source_timestamp: int,
) -> ReleaseAssets:
    """Build a sorted archive, manifest, and checksum file for a tagged catalog."""
    catalog_version = require_release_tag(tag)
    if source_timestamp < 315532800 or source_timestamp > 4354819199:
        raise ValueError("source timestamp must be representable by the ZIP format")
    try:
        skills = load_catalog(catalog)
    except ValueError as error:
        raise ValueError(f"cannot package an invalid skill catalog: {error}") from error
    if not skills:
        raise ValueError("a catalog release must contain at least one skill")

    output_directory.mkdir(parents=True, exist_ok=True)
    archive, manifest, checksums = (output_directory / name for name in release_asset_names(tag))
    entries, _ = write_catalog_archive(skills, archive, zip_timestamp(source_timestamp))
    write_json(
        manifest,
        {
            "schema_version": MANIFEST_SCHEMA_VERSION,
            "catalog_version": catalog_version,
            "tag": tag,
            "skills": entries,
        },
    )
    if manifest.stat().st_size > release_contract.MAX_RELEASE_MANIFEST_SIZE:
        raise ValueError("release manifest exceeds the supported size")
    write_checksums(checksums, (archive, manifest))

    return ReleaseAssets(
        archive=archive,
        manifest=manifest,
        checksums=checksums,
        catalog_version=catalog_version,
    )


def zip_timestamp(source_timestamp: int) -> tuple[int, int, int, int, int, int]:
    """Convert a Git Unix timestamp to the ZIP format's UTC, two-second resolution."""
    date_time = datetime.fromtimestamp(source_timestamp, tz=UTC)
    return (
        date_time.year,
        date_time.month,
        date_time.day,
        date_time.hour,
        date_time.minute,
        date_time.second - date_time.second % 2,
    )


def main(argv: list[str] | None = None) -> int:
    """Build release assets from a checked-out, verified Git tag."""
    parser = argparse.ArgumentParser(description="Build deterministic ai-skills release assets.")
    parser.add_argument("--catalog", type=Path, default=Path("src/skills"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--source-timestamp", type=int, required=True)
    args = parser.parse_args(argv)

    try:
        assets = build_release_assets(
            catalog=args.catalog,
            output_directory=args.output_dir,
            tag=args.tag,
            source_timestamp=args.source_timestamp,
        )
    except (OSError, ValueError) as error:
        print(f"Release build failed: {error}", file=sys.stderr)
        return 1
    print(f"Built {assets.archive}")
    print(f"Built {assets.manifest}")
    print(f"Built {assets.checksums}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
