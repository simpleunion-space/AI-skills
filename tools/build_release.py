"""Build deterministic release assets for the canonical skill catalog."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import yaml

from tools.validate_skills import SEMVER_PATTERN, validate_catalog

COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")
MANIFEST_SCHEMA_VERSION = 1
ASSET_PREFIX = "ai-skills"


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
    commit: str,
    commit_timestamp: int,
) -> ReleaseAssets:
    """Build a sorted archive, manifest, and checksum file for a tagged catalog."""
    catalog_version = validate_release_source(catalog, tag, commit, commit_timestamp)
    output_directory.mkdir(parents=True, exist_ok=True)

    archive = output_directory / f"{ASSET_PREFIX}-{tag}.zip"
    manifest = output_directory / f"{ASSET_PREFIX}-{tag}-manifest.json"
    checksums = output_directory / "SHA256SUMS"

    write_catalog_archive(catalog, archive, commit_timestamp)
    manifest_payload = build_manifest(catalog, catalog_version, tag, commit)
    write_json(manifest, manifest_payload)
    write_checksums(checksums, (archive, manifest))

    return ReleaseAssets(
        archive=archive,
        manifest=manifest,
        checksums=checksums,
        catalog_version=catalog_version,
    )


def validate_release_source(
    catalog: Path,
    tag: str,
    commit: str,
    commit_timestamp: int,
) -> str:
    """Validate the immutable source identifiers before packaging catalog contents."""
    if not tag.startswith("v") or not SEMVER_PATTERN.fullmatch(tag[1:]):
        raise ValueError("tag must use the vX.Y.Z SemVer format")
    if not COMMIT_PATTERN.fullmatch(commit):
        raise ValueError("commit must be a lowercase 40- or 64-character Git object ID")
    if commit_timestamp < 315532800 or commit_timestamp > 4354819198:
        raise ValueError("commit timestamp must be representable by the ZIP format")

    errors = validate_catalog(catalog)
    if errors:
        raise ValueError("cannot package an invalid skill catalog:\n- " + "\n- ".join(errors))
    return tag[1:]


def build_manifest(catalog: Path, catalog_version: str, tag: str, commit: str) -> dict[str, object]:
    """Return schema-versioned metadata for every skill in the catalog."""
    skills = [
        skill_manifest_entry(skill_directory)
        for skill_directory in sorted(catalog.iterdir(), key=lambda path: path.name)
        if skill_directory.is_dir() and not skill_directory.name.startswith(".")
    ]
    return {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "catalog_version": catalog_version,
        "tag": tag,
        "commit": commit,
        "skills": skills,
    }


def skill_manifest_entry(skill_directory: Path) -> dict[str, str]:
    """Read portable skill metadata and calculate a stable tree hash."""
    contents = (skill_directory / "SKILL.md").read_text(encoding="utf-8")
    frontmatter = parse_frontmatter(contents, skill_directory / "SKILL.md")
    metadata = frontmatter["metadata"]
    assert isinstance(metadata, dict)
    return {
        "name": frontmatter["name"],
        "version": metadata["version"],
        "description": frontmatter["description"],
        "content_sha256": hash_skill_contents(skill_directory),
    }


def parse_frontmatter(contents: str, skill_file: Path) -> dict[str, object]:
    """Load frontmatter after catalog validation has guaranteed its required fields."""
    closing_marker = contents.find("\n---\n", len("---\n"))
    if closing_marker == -1:
        raise ValueError(f"{skill_file}: frontmatter closing marker is missing")
    parsed = yaml.safe_load(contents[len("---\n") : closing_marker])
    if not isinstance(parsed, dict):
        raise ValueError(f"{skill_file}: frontmatter must be a mapping")
    return parsed


def hash_skill_contents(skill_directory: Path) -> str:
    """Hash skill paths and bytes in a fixed order without filesystem metadata."""
    digest = hashlib.sha256()
    for file_path in skill_files(skill_directory):
        relative_path = file_path.relative_to(skill_directory).as_posix()
        digest.update(relative_path.encode("utf-8"))
        digest.update(b"\0")
        with file_path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(64 * 1024), b""):
                digest.update(chunk)
        digest.update(b"\0")
    return digest.hexdigest()


def skill_files(skill_directory: Path) -> list[Path]:
    """Return all regular skill files in their portable archive order."""
    paths = sorted(
        skill_directory.rglob("*"),
        key=lambda path: path.relative_to(skill_directory).as_posix(),
    )
    files: list[Path] = []
    for path in paths:
        if path.is_symlink():
            raise ValueError(f"{path}: symbolic links are not supported in release assets")
        if path.is_file():
            files.append(path)
    return files


def write_catalog_archive(catalog: Path, archive: Path, commit_timestamp: int) -> None:
    """Write the skill tree as a deterministic ZIP with commit-derived timestamps."""
    timestamp = zip_timestamp(commit_timestamp)
    with zipfile.ZipFile(
        archive,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
        strict_timestamps=True,
    ) as package:
        for skill_directory in sorted(catalog.iterdir(), key=lambda path: path.name):
            if not skill_directory.is_dir() or skill_directory.name.startswith("."):
                continue
            for file_path in skill_files(skill_directory):
                archive_path = (
                    Path("skills") / skill_directory.name / file_path.relative_to(skill_directory)
                )
                entry = zipfile.ZipInfo(archive_path.as_posix(), date_time=timestamp)
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                package.writestr(
                    entry,
                    file_path.read_bytes(),
                    compress_type=zipfile.ZIP_DEFLATED,
                    compresslevel=9,
                )


def zip_timestamp(commit_timestamp: int) -> tuple[int, int, int, int, int, int]:
    """Convert a Git Unix timestamp to the ZIP format's UTC, two-second resolution."""
    date_time = datetime.fromtimestamp(commit_timestamp, tz=UTC)
    return (
        date_time.year,
        date_time.month,
        date_time.day,
        date_time.hour,
        date_time.minute,
        date_time.second - date_time.second % 2,
    )


def write_json(path: Path, payload: dict[str, object]) -> None:
    """Write stable, human-readable JSON without platform-dependent newlines."""
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def write_checksums(path: Path, assets: tuple[Path, Path]) -> None:
    """Write GNU-style SHA-256 records for every distributable asset."""
    records = [f"{sha256_file(asset)}  {asset.name}" for asset in assets]
    path.write_text("\n".join(records) + "\n", encoding="utf-8", newline="\n")


def sha256_file(path: Path) -> str:
    """Return the SHA-256 digest for one asset file."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(64 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main(argv: list[str] | None = None) -> int:
    """Build release assets from a checked-out, verified Git tag."""
    parser = argparse.ArgumentParser(description="Build deterministic AiSkills release assets.")
    parser.add_argument("--catalog", type=Path, default=Path("src/skills"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--commit-timestamp", type=int, required=True)
    args = parser.parse_args(argv)

    assets = build_release_assets(
        catalog=args.catalog,
        output_directory=args.output_dir,
        tag=args.tag,
        commit=args.commit,
        commit_timestamp=args.commit_timestamp,
    )
    print(f"Built {assets.archive}")
    print(f"Built {assets.manifest}")
    print(f"Built {assets.checksums}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
