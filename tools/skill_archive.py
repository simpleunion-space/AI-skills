"""Write catalog archives and derive their content digests from the same bytes."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

from tools.validate_skills import Skill, entry_kind

CHUNK_SIZE = 64 * 1024
MANIFEST_SCHEMA_VERSION = 1


def write_catalog_archive(
    skills: list[Skill],
    archive: Path,
    timestamp: tuple[int, int, int, int, int, int],
) -> tuple[list[dict[str, str]], str]:
    """Write all canonical files, returning skill entries and the catalog digest."""
    catalog_digest = hashlib.sha256()
    skill_digests = {skill.name: hashlib.sha256() for skill in skills}
    frontmatter_digests = {skill.name: skill.skill_file_sha256 for skill in skills}
    files = sorted(
        (f"{skill.name}/{file.relative_to(skill.root).as_posix()}", file)
        for skill in skills
        for file in skill.files
    )
    with zipfile.ZipFile(archive, mode="w", compression=zipfile.ZIP_DEFLATED) as package:
        for catalog_path, path in files:
            skill_name, skill_path = catalog_path.split("/", 1)
            content_digest = archive_file(package, catalog_path, path, timestamp)
            if skill_path == "SKILL.md" and content_digest != frontmatter_digests[skill_name]:
                raise ValueError(f"{path}: changed during packaging")
            catalog_digest.update(digest_record(catalog_path, content_digest))
            skill_digests[skill_name].update(digest_record(skill_path, content_digest))

    entries = [
        {
            "name": skill.name,
            "version": skill.version,
            "description": skill.description,
            "content_sha256": skill_digests[skill.name].hexdigest(),
        }
        for skill in skills
    ]
    return entries, catalog_digest.hexdigest()


def archive_file(
    package: zipfile.ZipFile,
    catalog_path: str,
    path: Path,
    timestamp: tuple[int, int, int, int, int, int],
) -> bytes:
    if entry_kind(path) != "file":
        raise ValueError(f"{path}: expected a regular file during packaging")
    entry = zipfile.ZipInfo(f"skills/{catalog_path}", date_time=timestamp)
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    entry.compress_type = zipfile.ZIP_DEFLATED
    entry.file_size = path.stat().st_size
    digest = hashlib.sha256()
    with path.open("rb") as source, package.open(entry, mode="w") as target:
        for chunk in iter(lambda: source.read(CHUNK_SIZE), b""):
            digest.update(chunk)
            target.write(chunk)
    return digest.digest()


def digest_record(relative: str, content_digest: bytes) -> bytes:
    """Serialize a path and file digest without ambiguity between records."""
    encoded_path = relative.encode("utf-8")
    return len(encoded_path).to_bytes(8, "big") + encoded_path + content_digest


def write_json(path: Path, payload: dict[str, object]) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def write_checksums(path: Path, assets: tuple[Path, Path]) -> None:
    records = [f"{sha256_file(asset)}  {asset.name}" for asset in assets]
    path.write_text("\n".join(records) + "\n", encoding="utf-8", newline="\n")


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
