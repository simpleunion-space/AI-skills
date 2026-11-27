import hashlib
from pathlib import Path


def write_changelog_pair(root: Path, russian: str, english: str) -> None:
    source = russian.encode("utf-8")
    (root / "CHANGELOG.md").write_bytes(source)
    digest = hashlib.sha256(source).hexdigest()
    (root / "CHANGELOG_EN.md").write_bytes(
        f"<!-- source-sha256: {digest} -->\n\n{english}".encode()
    )


def write_skill_changelogs(root: Path, version: str) -> None:
    write_changelog_pair(
        root,
        f"# История изменений\n\n## {version}\n\n### Добавлено\n\n- Добавлена возможность.\n",
        f"# Changelog\n\n## {version}\n\n### Added\n\n- Add a capability.\n",
    )
