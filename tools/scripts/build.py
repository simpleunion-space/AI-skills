"""Build and replace the two local output directories on the same filesystem."""

import fcntl
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import mkdtemp

from tools.build_catalog import build_catalog_assets
from tools.build_site import build_site
from tools.check_translations import checked_path_kind, scan_documentation
from tools.validate_skills import directory_entries

OUTPUTS = ("catalog", "site")
STAGING_PREFIX = ".ai-skills-stage-"
STAGING_NAME = re.compile(re.escape(STAGING_PREFIX) + r"[a-z0-9_]{8}")
STAGING_MARKER = ".ai-skills-build-stage"
MARKER_CONTENT = b"ai-skills local build\n"
JOURNAL_NAME = ".build-transaction.json"


class RecoveryRequired(OSError):
    """Keep the staging directory when the former output could not be restored."""


def directory_exists(path: Path) -> bool:
    if path.is_symlink() or path.is_junction():
        raise ValueError(f"Refusing a linked directory: {path}")
    if path.is_dir():
        return True
    if path.exists():
        raise ValueError(f"Expected a directory: {path}")
    return False


def recover_transaction(build_root: Path) -> Path | None:
    """Restore the previous outputs under the build lock."""
    journal = build_root / JOURNAL_NAME
    try:
        if journal.is_symlink() or journal.is_junction():
            raise ValueError("the journal is linked")
        if not journal.exists():
            return None
        if not journal.is_file():
            raise ValueError("the journal is not a regular file")
        record = json.loads(journal.read_text(encoding="utf-8"))
        name, originals = record["staging"], record["originals"]
        if (
            not isinstance(name, str)
            or not name.startswith(STAGING_PREFIX)
            or "/" in name
            or "\\" in name
            or not isinstance(originals, list)
            or any(output not in OUTPUTS for output in originals)
        ):
            raise ValueError("the journal has invalid output paths")
        staging = build_root / name
        backup = staging / "previous"
        if not directory_exists(staging) or not directory_exists(backup):
            raise ValueError("the recorded staging directory or backup is missing")

        for output in OUTPUTS:
            target, new, old = build_root / output, staging / output, backup / output
            live, staged, saved = map(directory_exists, (target, new, old))
            if not saved and output in originals:
                # The original has not moved yet, or recovery has already restored it.
                if not live or not staged:
                    raise ValueError(f"cannot locate the original {output} directory")
                continue
            if live == staged or (saved and output not in originals):
                raise ValueError(f"unexpected recovery state for {output}")
            if live:
                os.replace(target, new)
            if saved:
                os.replace(old, target)
        journal.unlink()
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise RecoveryRequired(f"Cannot recover build outputs using {journal}: {exc}") from exc
    return staging


@contextmanager
def locked_build(build_root: Path):
    descriptor = os.open(
        build_root / ".build.lock",
        os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
        0o600,
    )
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError(f"Expected a regular build lock: {build_root / '.build.lock'}")
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def recover_outputs(build_root: Path) -> None:
    """Recover the journal and remove marked staging directories under the lock."""
    if (abandoned := recover_transaction(build_root)) is not None:
        shutil.rmtree(abandoned)
    for path in build_root.iterdir():
        if not STAGING_NAME.fullmatch(path.name) or path.is_symlink() or path.is_junction():
            continue
        marker = path / STAGING_MARKER
        if path.is_dir() and not marker.is_symlink() and marker.is_file():
            if marker.read_bytes() == MARKER_CONTENT:
                shutil.rmtree(path)


def replace_outputs(build_root: Path, staging: Path) -> None:
    """Install both outputs under the build lock."""
    backup = staging / "previous"
    backup.mkdir()
    originals = [name for name in OUTPUTS if directory_exists(build_root / name)]
    if not all(directory_exists(staging / name) for name in OUTPUTS):
        raise ValueError(f"Both outputs must be staged in {staging}")
    journal = build_root / JOURNAL_NAME
    record = staging / "transaction.json"
    record.write_text(
        json.dumps({"staging": staging.name, "originals": originals}), encoding="utf-8"
    )
    try:
        os.replace(record, journal)
        for name in originals:
            os.replace(build_root / name, backup / name)
        for name in OUTPUTS:
            os.replace(staging / name, build_root / name)
        journal.unlink()
    except BaseException:
        recover_transaction(build_root)
        raise


def snapshot_sources(root: Path, snapshot: Path) -> None:
    """Capture a single input tree for the catalog and both language sites."""
    errors: list[str] = []
    files = scan_documentation(root, errors)
    if errors:
        raise ValueError("\n".join(errors))
    if not directory_exists(root / "src") or not directory_exists(root / "src/skills"):
        raise ValueError("Missing source catalog: src/skills")
    pending = [root / "src/skills"]
    while pending:
        directory = pending.pop()
        (snapshot / directory.relative_to(root)).mkdir(parents=True)
        for path, kind in directory_entries(directory):
            if kind == "directory":
                pending.append(path)
            else:
                files.append(path)
    for source in files:
        if checked_path_kind(source, errors) != "file":
            raise ValueError(f"Source changed while creating the build snapshot: {source}")
        target = snapshot / source.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target, follow_symlinks=False)


def build(root: Path) -> None:
    build_root = root / "build"
    directory_exists(build_root)
    build_root.mkdir(exist_ok=True)
    with locked_build(build_root):
        recover_outputs(build_root)
        staging = Path(mkdtemp(prefix=STAGING_PREFIX, dir=build_root))
        try:
            (staging / STAGING_MARKER).write_bytes(MARKER_CONTENT)
            snapshot = staging / "source"
            snapshot_sources(root, snapshot)
            build_catalog_assets(snapshot / "src/skills", staging / "catalog")
            build_site(staging / "site", source_root=snapshot)
            replace_outputs(build_root, staging)
        finally:
            if not (build_root / JOURNAL_NAME).exists():
                shutil.rmtree(staging)


def main() -> int:
    try:
        build(Path.cwd())
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print("Built the local catalog and site in build/.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
