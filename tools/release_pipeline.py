"""Verify, prepare, and publish an ai-skills catalog release in GitHub Actions."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict, deque
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from tools import release_contract
from tools.github_release_api import GitHub
from tools.release_contract import (
    SEMVER_PATTERN,
    release_asset_names,
    release_ref,
    require_release_tag,
    semver_precedence,
)

ASSET_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
REQUIRED_SKILL_FILES = {"SKILL.md", "CHANGELOG.md", "CHANGELOG_EN.md"}


@dataclass(frozen=True)
class Baseline:
    tag: str
    manifest_digest: str
    versions: dict[str, str]


@dataclass(frozen=True)
class ReleasePayload:
    assets: dict[str, Path]
    digests: dict[str, str]
    notes_file: Path
    baseline: Baseline | None


def git(*arguments: str) -> bytes:
    return subprocess.check_output(["git", *arguments])


def require_tag_checkout(tag: str) -> None:
    ref = release_ref(tag)
    if git("rev-list", "--count", f"HEAD...{ref}", "--").strip() != b"0":
        raise ValueError(f"checkout must match the release tag {ref}")


def require_remote_tag(tag: str) -> None:
    ref = release_ref(tag)
    # Git refuses to overwrite an existing tag without a forced refspec.
    try:
        git("fetch", "--no-tags", "--no-write-fetch-head", "origin", f"{ref}:{ref}")
    except subprocess.CalledProcessError as error:
        raise ValueError(f"could not confirm unchanged remote release tag {ref}") from error


def verify_source(api: GitHub, tag: str, event_ref: str) -> None:
    """Check that the job is building the exact pushed version tag."""
    ref = release_ref(tag)
    if event_ref != ref:
        raise ValueError(f"expected tag event {ref}, received {event_ref}")
    require_tag_checkout(tag)
    require_remote_tag(tag)
    require_unpublished(api, tag)


def require_unpublished(api: GitHub, tag: str) -> dict | None:
    release = api.find_release(tag)
    if release is not None and release["draft"] is not True:
        raise ValueError(f"{tag}: published release cannot be changed")
    return release


def published_catalog_versions(
    api: GitHub, current_tag: str, *, stable_only: bool = False
) -> Iterator[tuple[str, str]]:
    for entry in api.pages("releases"):
        previous = entry["tag_name"]
        published = entry["published_at"]
        if (
            previous == current_tag
            or entry["draft"] is not False
            or not published
            or not previous.startswith("v")
            or not SEMVER_PATTERN.fullmatch(previous[1:])
            or (stable_only and entry["prerelease"])
        ):
            continue
        yield previous, published


def previous_baseline(api: GitHub, tag: str) -> str | None:
    """Pick the least number of parent edges, then newest publication and exact tag."""
    candidates: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for previous, published in published_catalog_versions(api, tag):
        ref = release_ref(previous)
        try:
            commit = git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").decode().strip()
        except subprocess.CalledProcessError as error:
            raise ValueError(
                f"{previous}: published baseline tag is missing or not a commit"
            ) from error
        candidates[commit].append((published, previous))
    if not candidates:
        return None

    history = git("rev-list", "--parents", release_ref(tag), "--").decode().splitlines()
    parents = {parts[0]: parts[1:] for line in history if (parts := line.split())}
    if not parents:
        raise ValueError(f"{tag}: no commits in release tag history")
    root = next(iter(parents))
    visited = {root}
    pending = deque([root])
    while pending:
        matching = []
        for _ in range(len(pending)):
            commit = pending.popleft()
            matching.extend(candidates.get(commit, ()))
            for parent in parents[commit]:
                if parent not in visited:
                    visited.add(parent)
                    pending.append(parent)
        if matching:
            return max(matching)[1]
    return None


def should_make_latest(api: GitHub, tag: str) -> bool:
    version = require_release_tag(tag)
    if "-" in version.partition("+")[0]:
        return False
    current = semver_precedence(version)
    return all(
        previous < current
        for candidate, _ in published_catalog_versions(api, tag, stable_only=True)
        if (previous := semver_precedence(require_release_tag(candidate)))[1]
    )


def read_baseline(api: GitHub, tag: str) -> Baseline | None:
    """Read the prior published inventory from its checked release asset."""
    previous = previous_baseline(api, tag)
    if previous is None:
        return None
    release = api.find_release(previous)
    if release is None or release["draft"] is not False or not release["published_at"]:
        raise ValueError(f"{previous}: baseline is no longer a published release")
    manifest_name = release_asset_names(previous)[1]
    matches = [
        asset
        for asset in api.pages(f"releases/{int(release['id'])}/assets")
        if asset["name"] == manifest_name
    ]
    if len(matches) != 1 or matches[0]["state"] != "uploaded":
        raise ValueError(f"{previous}: expected one uploaded baseline manifest {manifest_name}")
    asset = matches[0]
    size = asset.get("size")
    digest = asset.get("digest")
    if (
        type(size) is not int
        or not 0 < size <= release_contract.MAX_RELEASE_MANIFEST_SIZE
        or not isinstance(digest, str)
        or not ASSET_DIGEST.fullmatch(digest)
    ):
        raise ValueError(f"{previous}: invalid baseline manifest asset metadata")
    data = api.download_asset(int(asset["id"]), size)
    if f"sha256:{hashlib.sha256(data).hexdigest()}" != digest:
        raise ValueError(f"{previous}: baseline manifest SHA-256 does not match GitHub")
    api.verify_manifest_attestation(previous, data)
    return Baseline(previous, digest, manifest_versions(read_manifest(data, previous)))


def read_manifest(raw: bytes, tag: str) -> dict[str, dict[str, str]]:
    """Check the released manifest schema and return its entries by skill name."""
    from tools.skill_archive import MANIFEST_SCHEMA_VERSION
    from tools.validate_skills import validate_name, validate_path_component

    version = require_release_tag(tag)
    if len(raw) > release_contract.MAX_RELEASE_MANIFEST_SIZE:
        raise ValueError("release manifest exceeds the supported size")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_json_keys)
    if (
        not isinstance(data, dict)
        or set(data) != {"schema_version", "tag", "catalog_version", "skills"}
        or type(data["schema_version"]) is not int
        or data["schema_version"] != MANIFEST_SCHEMA_VERSION
        or data["tag"] != tag
        or data["catalog_version"] != version
    ):
        raise ValueError("release manifest does not describe the selected version tag")
    skills = data["skills"]
    if not isinstance(skills, list) or not skills:
        raise ValueError("the release manifest must contain at least one skill")
    entries = {}
    for skill in skills:
        if (
            not isinstance(skill, dict)
            or set(skill) != {"name", "version", "description", "content_sha256"}
            or not all(isinstance(value, str) for value in skill.values())
        ):
            raise ValueError("invalid skill entry in release manifest")
        name = skill["name"]
        if name in entries or validate_name(Path(name), Path("manifest"), name):
            raise ValueError(f"invalid or duplicate manifest skill name {name!r}")
        validate_path_component(name)
        if (
            not SEMVER_PATTERN.fullmatch(skill["version"])
            or not skill["description"].strip()
            or len(skill["description"]) > 1024
            or not ASSET_DIGEST.fullmatch(f"sha256:{skill['content_sha256']}")
        ):
            raise ValueError(f"{name}: invalid release manifest skill metadata")
        entries[name] = skill
    return entries


def unique_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def manifest_versions(entries: dict[str, dict[str, str]]) -> dict[str, str]:
    return {name: skill["version"] for name, skill in entries.items()}


def validate_archive(path: Path, manifest: dict[str, dict[str, str]]) -> None:
    """Match the ZIP inventory, frontmatter and file digests to the manifest without extracting."""
    from tools.skill_archive import digest_record
    from tools.validate_skills import (
        decode_markdown,
        get_skill_version,
        split_frontmatter,
        validate_path_component,
    )

    paths: dict[str, str] = {}
    directories: set[str] = set()
    files = {name: set() for name in manifest}
    digests = {name: hashlib.sha256() for name in manifest}
    with ZipFile(path) as archive:
        for info in sorted(archive.infolist(), key=lambda entry: entry.orig_filename):
            filename = info.orig_filename
            parts = filename.split("/")
            if (
                len(parts) < 3
                or parts[0] != "skills"
                or parts[1] not in manifest
                or info.create_system != 3
                or info.external_attr >> 16 != 0o100644
            ):
                raise ValueError(f"unexpected release ZIP entry {filename!r}")
            name, *relative_parts = parts[1:]
            for index, part in enumerate(relative_parts, 2):
                if not part:
                    raise ValueError(f"unexpected release ZIP entry {filename!r}")
                validate_path_component(part)
                prefix = "/".join(parts[: index + 1])
                previous = paths.setdefault(prefix.casefold(), prefix)
                if previous != prefix:
                    raise ValueError(f"release ZIP path collision at {prefix!r}")
                if index + 1 < len(parts):
                    if "/".join(parts[2 : index + 1]) in files[name]:
                        raise ValueError(f"release ZIP path collision at {prefix!r}")
                    directories.add(prefix)

            relative = "/".join(relative_parts)
            if relative in files[name] or filename in directories:
                raise ValueError(f"release ZIP path collision at {filename!r}")
            files[name].add(relative)
            with archive.open(info) as stream:
                if relative == "SKILL.md":
                    path_in_archive = Path(filename)
                    contents = stream.read()
                    frontmatter, _, errors = split_frontmatter(
                        path_in_archive, decode_markdown(path_in_archive, contents)
                    )
                    expected = manifest[name]
                    if (
                        errors
                        or frontmatter is None
                        or frontmatter.get("name") != name
                        or frontmatter.get("description") != expected["description"]
                        or get_skill_version(frontmatter) != expected["version"]
                    ):
                        raise ValueError(f"{name}: release ZIP frontmatter does not match manifest")
                    digest = hashlib.sha256(contents).digest()
                else:
                    digest = hashlib.file_digest(stream, "sha256").digest()
            digests[name].update(digest_record(relative, digest))

    for name, expected in manifest.items():
        if not REQUIRED_SKILL_FILES <= files[name]:
            raise ValueError(f"{name}: release ZIP is missing required skill files")
        if digests[name].hexdigest() != expected["content_sha256"]:
            raise ValueError(f"{name}: release ZIP content SHA-256 does not match manifest")


def materialize_tag(tag: str, destination: Path, *, history_only: bool = False) -> None:
    """Read regular Git blobs exactly as stored, without checkout or archive filters."""
    from tools.validate_skills import validate_path_component

    ref = release_ref(tag)
    roots = ("CHANGELOG.md", "CHANGELOG_EN.md", "src/skills")
    inventory = git("ls-tree", "-rz", "--full-tree", ref, "--", *roots)
    (destination / "src" / "skills").mkdir(parents=True)
    for record in inventory.split(b"\0"):
        if not record:
            continue
        header, _, encoded_path = record.partition(b"\t")
        mode, kind, _ = header.split()
        name = encoded_path.decode("utf-8")
        components = name.split("/")
        if history_only and components[-1] not in {"CHANGELOG.md", "CHANGELOG_EN.md"}:
            continue
        if name not in roots[:2] and (components[:2] != ["src", "skills"] or len(components) < 3):
            raise ValueError(f"{tag}: unexpected path in release tree: {name!r}")
        if kind != b"blob" or mode not in {b"100644", b"100755"}:
            raise ValueError(f"{tag}: expected a regular Git blob at {name!r}")
        for component in components:
            validate_path_component(component)
        path = destination.joinpath(*components)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(git("cat-file", "blob", f"{ref}:{name}"))


def verify_changelog_history(previous: Path, current: Path, continuing: set[str]) -> None:
    from tools.changelog import read_changelogs, validate_catalog_history
    from tools.validate_skills import validate_skill_history

    for old_sections, new_sections in zip(
        read_changelogs(previous), read_changelogs(current), strict=True
    ):
        validate_catalog_history(old_sections, new_sections)
    validate_skill_history(previous / "src/skills", current / "src/skills", continuing)


def prepare_payload(api: GitHub, tag: str, output: Path) -> None:
    """Build release files and validate their catalog version delta in the read-only job."""
    from tools.build_release import build_release_assets
    from tools.changelog import release_notes

    require_tag_checkout(tag)
    baseline = read_baseline(api, tag)
    with tempfile.TemporaryDirectory(prefix="ai-skills-release-") as directory:
        source = Path(directory) / "current"
        materialize_tag(tag, source)
        assets = build_release_assets(
            source / "src" / "skills",
            output / "assets",
            tag,
            int(git("show", "-s", "--format=%ct", f"{release_ref(tag)}^{{commit}}").strip()),
        )
        current = manifest_versions(read_manifest(assets.manifest.read_bytes(), tag))
        previous = baseline.versions if baseline else {}
        if baseline:
            previous_source = Path(directory) / "previous"
            materialize_tag(baseline.tag, previous_source, history_only=True)
            verify_changelog_history(previous_source, source, previous.keys() & current.keys())
        notes = release_notes(source, tag, previous, current)
    (output / "release-notes.md").write_text(notes, encoding="utf-8", newline="\n")
    (output / "baseline.json").write_text(
        json.dumps(asdict(baseline) if baseline else None) + "\n", encoding="utf-8", newline="\n"
    )
    read_payload(tag, output)


def read_payload(tag: str, root: Path) -> ReleasePayload:
    """Validate the transferred workflow artifact before attestation or publication."""
    assets_dir = root / "assets"
    names = release_asset_names(tag)
    if {entry.name for entry in assets_dir.iterdir()} != set(names):
        raise ValueError("release payload must contain exactly the three expected assets")
    assets = {name: assets_dir / name for name in names}
    if assets[names[1]].stat().st_size > release_contract.MAX_RELEASE_MANIFEST_SIZE:
        raise ValueError("release manifest exceeds the supported size")
    digests = {name: f"sha256:{file_digest(path)}" for name, path in assets.items()}
    expected_sums = "".join(
        f"{digests[name].removeprefix('sha256:')}  {name}\n" for name in names[:2]
    )
    if assets[names[2]].read_bytes() != expected_sums.encode("utf-8"):
        raise ValueError("SHA256SUMS does not match the ZIP and manifest")
    with assets[names[1]].open("rb") as stream:
        manifest = read_manifest(stream.read(release_contract.MAX_RELEASE_MANIFEST_SIZE + 1), tag)
    validate_archive(assets[names[0]], manifest)

    notes_file = root / "release-notes.md"
    if not notes_file.read_text(encoding="utf-8").strip():
        raise ValueError("release notes are empty")
    baseline = json.loads(
        (root / "baseline.json").read_text(encoding="utf-8"), object_pairs_hook=unique_json_keys
    )
    if baseline is not None and (
        not isinstance(baseline, dict)
        or set(baseline) != {"tag", "manifest_digest", "versions"}
        or not isinstance(baseline["tag"], str)
        or not isinstance(baseline["manifest_digest"], str)
        or not ASSET_DIGEST.fullmatch(baseline["manifest_digest"])
        or not isinstance(baseline["versions"], dict)
        or not baseline["versions"]
        or any(
            not isinstance(version, str) or not SEMVER_PATTERN.fullmatch(version)
            for version in baseline["versions"].values()
        )
    ):
        raise ValueError("release baseline must describe a published catalog version")
    if baseline is not None:
        require_release_tag(baseline["tag"])
        baseline = Baseline(**baseline)
    return ReleasePayload(assets, digests, notes_file, baseline)


def file_digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"expected a regular release file: {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require_draft(api: GitHub, tag: str, release_id: int) -> None:
    release = api.request("GET", f"releases/{release_id}")
    if release["tag_name"] != tag or release["draft"] is not True:
        raise ValueError(f"{tag}: release {release_id} is no longer the expected draft")


def reconcile_assets(api: GitHub, tag: str, release_id: int, payload: ReleasePayload) -> None:
    """Keep good draft assets, replacing only damaged or stale assets."""
    kept: set[str] = set()
    for entry in list(api.pages(f"releases/{release_id}/assets")):
        name = entry["name"]
        if (
            name in payload.digests
            and entry["state"] == "uploaded"
            and entry.get("digest") == payload.digests[name]
            and name not in kept
        ):
            kept.add(name)
        else:
            require_draft(api, tag, release_id)
            api.request("DELETE", f"releases/assets/{int(entry['id'])}")

    for name, path in payload.assets.items():
        if name not in kept:
            require_draft(api, tag, release_id)
            api.upload_asset(release_id, path)

    actual = list(api.pages(f"releases/{release_id}/assets"))
    verified = {
        asset["name"]: asset.get("digest") for asset in actual if asset["state"] == "uploaded"
    }
    if len(actual) != len(payload.digests) or verified != payload.digests:
        raise ValueError(f"{tag}: uploaded assets do not match the expected names and SHA-256")


def publish(api: GitHub, tag: str, root: Path) -> None:
    """Acquire or resume the draft and publish it only after the final verification."""
    version = require_release_tag(tag)
    require_tag_checkout(tag)
    require_remote_tag(tag)
    release = require_unpublished(api, tag)
    payload = read_payload(tag, root)
    if payload.baseline != read_baseline(api, tag):
        raise ValueError(f"{tag}: previous published catalog has changed since the build")

    prerelease = "-" in version.partition("+")[0]
    if release is None:
        api.create_draft(tag, payload.notes_file, prerelease)
        release = require_unpublished(api, tag)
        if release is None:
            raise ValueError(f"{tag}: GitHub did not return the newly created draft")

    release_id = int(release["id"])
    reconcile_assets(api, tag, release_id, payload)
    notes = payload.notes_file.read_text(encoding="utf-8")
    latest = "true" if should_make_latest(api, tag) else "false"
    require_draft(api, tag, release_id)
    require_remote_tag(tag)
    result = api.request(
        "PATCH",
        f"releases/{release_id}",
        json_body={
            "body": notes,
            "draft": False,
            "name": tag,
            "prerelease": prerelease,
            "make_latest": latest,
        },
    )
    if result["id"] != release_id or result["tag_name"] != tag or result["draft"] is not False:
        raise ValueError(f"{tag}: GitHub did not confirm publication of release {release_id}")
    print(f"Published {tag} ({release_id}).")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    verify = commands.add_parser("verify-source")
    verify.add_argument("--event-ref", required=True)

    commands.add_parser("prepare")
    commands.add_parser("inspect")
    commands.add_parser("publish")

    for name, command in commands.choices.items():
        command.add_argument("--tag", required=True)
        if name != "verify-source":
            command.add_argument("--payload", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        require_release_tag(args.tag)
        if args.command == "inspect":
            read_payload(args.tag, args.payload)
            return 0
        api = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"])
        if args.command == "verify-source":
            verify_source(api, args.tag, args.event_ref)
        elif args.command == "prepare":
            prepare_payload(api, args.tag, args.payload)
        else:
            publish(api, args.tag, args.payload)
    except (
        OSError,
        ValueError,
        RuntimeError,
        subprocess.CalledProcessError,
        KeyError,
        BadZipFile,
    ) as error:
        print(f"Release error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
