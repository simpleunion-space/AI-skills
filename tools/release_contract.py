"""Identifiers shared by catalog validation, packaging, and publication."""

import re

MAX_RELEASE_MANIFEST_SIZE = 16 * 1024 * 1024

SEMVER_PATTERN = re.compile(
    r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
    r"(?:\.(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*))*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$",
)


def semver_precedence(
    version: str,
) -> tuple[tuple[tuple[int, str], ...], bool, tuple[tuple[bool, int, str], ...]]:
    """Return a sortable SemVer key that ignores build metadata."""
    if not SEMVER_PATTERN.fullmatch(version):
        raise ValueError(f"{version!r}: expected a SemVer version")
    core, separator, prerelease = version.partition("+")[0].partition("-")
    core_numbers = tuple((len(number), number) for number in core.split("."))
    identifiers = (
        tuple(
            (False, len(part), part) if part.isdigit() else (True, 0, part)
            for part in prerelease.split(".")
        )
        if separator
        else ()
    )
    return core_numbers, not separator, identifiers


def require_release_tag(tag: str) -> str:
    """Return the catalog version from a full, valid SemVer tag."""
    if not tag.startswith("v") or not SEMVER_PATTERN.fullmatch(tag[1:]):
        raise ValueError(f"{tag!r}: release tag must use the vX.Y.Z SemVer format")
    return tag[1:]


def release_ref(tag: str) -> str:
    """Return the fully qualified Git ref for a catalog version."""
    require_release_tag(tag)
    return f"refs/tags/{tag}"


def release_asset_names(tag: str) -> tuple[str, str, str]:
    """Use GitHub-safe filenames while preserving the original tag in metadata."""
    require_release_tag(tag)
    prefix = f"ai-skills-{tag.replace('+', '_')}"
    return f"{prefix}.zip", f"{prefix}-manifest.json", "SHA256SUMS"
