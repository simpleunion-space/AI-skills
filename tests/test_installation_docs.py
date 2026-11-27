"""Verify that the bilingual install examples use the same release contract."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from zipfile import ZipFile

import pytest

from tools.release_contract import release_asset_names
from tools.skill_archive import write_checksums

DOCS = Path(__file__).resolve().parents[1] / "docs"
TAG = "v1.0.0"
FILES = release_asset_names(TAG)


def install_snippets(language_suffix: str = "") -> list[tuple[str, str]]:
    source = (DOCS / f"installation{language_suffix}.md").read_text(encoding="utf-8")
    return re.findall(r"^\x60{3}(powershell|sh)\n(.*?)^\x60{3}$", source, re.M | re.S)


def test_install_examples_match_in_both_languages() -> None:
    snippets = install_snippets()
    assert [shell for shell, _ in snippets] == ["powershell", "sh"]
    assert snippets == install_snippets("_EN")
    for _, release in snippets:
        assert "2.106.0" in release
        assert "gh attestation verify" in release
        assert '--source-ref "refs/tags/$tag"' in release


@pytest.mark.parametrize("shell", ["sh", "powershell"])
def test_install_from_checkout_uses_the_selected_agent(tmp_path: Path, shell: str) -> None:
    (tmp_path / "project directory").mkdir()
    skill = tmp_path / "src/skills/create-repository"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("checkout", encoding="utf-8")
    command = dict(install_snippets())[shell].replace(".agents/skills", ".claude/skills", 1)
    if shell == "sh":
        command = command.replace("target=/path/to/my-project", "target='project directory'")
        argv = ["sh", "-c", command]
    else:
        command = command.replace(r"C:\work\my-project", "project directory")
        argv = ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command]

    subprocess.run(argv, cwd=tmp_path, check=True)
    destination = tmp_path / "project directory/.claude/skills/create-repository/SKILL.md"
    assert destination.read_text(encoding="utf-8") == "checkout"


@pytest.mark.skipif(os.name == "nt", reason="The documented POSIX shell runs in Docker Compose")
@pytest.mark.parametrize("shell", ["sh", "powershell"])
@pytest.mark.parametrize(
    ("defect", "expected_error"),
    [
        ("", ""),
        ("target", "project"),
        ("version", "GitHub CLI 2.106.0 or later is required."),
        ("missing-zip-sum", "SHA256SUMS does not match the ZIP and manifest."),
        ("missing-manifest-sum", "SHA256SUMS does not match the ZIP and manifest."),
        ("zip", "SHA256SUMS does not match the ZIP and manifest."),
        ("provenance", "attestation"),
        ("tag", "The manifest does not describe the selected tag and skill."),
        ("linked-project", "without links"),
        ("linked-parent", "without links"),
        ("occupied", "The target skill already exists."),
        ("concurrent", "The target skill already exists."),
    ],
)
def test_install_verifies_release_and_reserves_destination(
    tmp_path: Path, shell: str, defect: str, expected_error: str
) -> None:
    target = tmp_path / "project directory"
    external = tmp_path / "other project"
    external.mkdir()
    if defect == "linked-project":
        target.symlink_to(external, target_is_directory=True)
    elif defect != "target":
        target.mkdir()
    destination = target / ".agents" / "skills" / "create-repository"
    if defect == "linked-parent":
        (target / ".agents").symlink_to(external, target_is_directory=True)
    if defect == "occupied":
        destination.mkdir(parents=True)
        (destination / "SKILL.md").write_text("existing", encoding="utf-8")
    work = tmp_path / "downloads"
    work.mkdir()
    release = tmp_path / "release"
    release.mkdir()
    archive, manifest, sums = (release / name for name in FILES)
    with ZipFile(archive, "w") as package:
        for name in ("SKILL.md", "CHANGELOG.md", "CHANGELOG_EN.md"):
            package.writestr(f"skills/create-repository/{name}", f"# {name}\n")
    manifest.write_text(
        json.dumps(
            {
                "tag": "v1.0.1" if defect == "tag" else TAG,
                "catalog_version": TAG[1:],
                "skills": [{"name": "create-repository"}],
            }
        ),
        encoding="utf-8",
    )
    write_checksums(sums, (archive, manifest))
    if defect in {"missing-zip-sum", "missing-manifest-sum"}:
        rows = sums.read_text(encoding="utf-8").splitlines(keepends=True)
        sums.write_text(rows[1 if defect == "missing-zip-sum" else 0], encoding="utf-8")
    if defect == "zip":
        archive.write_bytes(b"damaged ZIP")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_gh = """import json, os, shutil, sys
from pathlib import Path

arguments = sys.argv[1:]
if arguments == ["--version"]:
    version = "2.105.0" if os.environ["DEFECT"] == "version" else "2.106.0"
    print(f"gh version {version} (test)")
elif arguments[:2] == ["release", "download"]:
    assert arguments[2] == "v1.0.0"
    destination = Path(arguments[arguments.index("--dir") + 1])
    for index, value in enumerate(arguments[:-1]):
        if value == "--pattern":
            name = arguments[index + 1]
            shutil.copyfile(Path(os.environ["RELEASE_FIXTURE"]) / name, destination / name)
elif arguments[:2] == ["attestation", "verify"]:
    arguments[2] = Path(arguments[2]).name
    with open(os.environ["ATTESTATIONS"], "a") as log:
        print(json.dumps(arguments[2:]), file=log)
    if os.environ["DEFECT"] == "provenance":
        sys.exit("Unable to verify attestation.")
    if os.environ["DEFECT"] == "concurrent" and arguments[2] == "SHA256SUMS":
        new_skill = Path(os.environ["INSTALL_DESTINATION"])
        new_skill.mkdir(parents=True)
        (new_skill / "SKILL.md").write_text("existing", encoding="utf-8")
else:
    sys.exit(2)
"""
    (bin_dir / "gh").write_text(fake_gh, encoding="utf-8")
    attestations = tmp_path / "attestations.jsonl"
    command = (
        dict(install_snippets())[shell]
        .replace("tag=''", "tag='v1.0.0'")
        .replace("$tag = ''", "$tag = 'v1.0.0'")
    )
    if shell == "sh":
        command = command.replace("target=/path/to/my-project", "target='project directory'")
        command = 'gh() { python3 "$TEST_BIN/gh" "$@"; }\n' + command
        argv = ["sh", "-c", command]
    else:
        command = command.replace(r"C:\work\my-project", "project directory")
        command = (
            "function gh {\n"
            '    & python3 "$env:TEST_BIN/gh" @args\n'
            "    $global:LASTEXITCODE = $LASTEXITCODE\n"
            "}\n" + command
        )
        argv = ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command]
    result = subprocess.run(
        argv,
        cwd=tmp_path,
        env={
            **os.environ,
            "TEST_BIN": str(bin_dir),
            "TMPDIR": work.name if shell == "sh" else str(work),
            "DEFECT": defect,
            "INSTALL_DESTINATION": str(destination),
            "RELEASE_FIXTURE": str(release),
            "ATTESTATIONS": str(attestations),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert not list(work.iterdir())
    assert not list(external.iterdir())
    if expected_error:
        assert result.returncode != 0
        assert expected_error.casefold() in result.stderr.casefold()
        if defect in {"occupied", "concurrent"}:
            assert [file.name for file in destination.iterdir()] == ["SKILL.md"]
            assert (destination / "SKILL.md").read_text(encoding="utf-8") == "existing"
        else:
            assert not destination.exists()
    else:
        assert result.returncode == 0, result.stderr
        assert {file.name for file in destination.iterdir()} == {
            "SKILL.md",
            "CHANGELOG.md",
            "CHANGELOG_EN.md",
        }
        checks = [json.loads(line) for line in attestations.read_text().splitlines()]
        assert [check[0] for check in checks] == list(FILES)
        for check in checks:
            assert check[1:] == [
                "--repo",
                "simpleunion-space/ai-skills",
                "--signer-workflow",
                "simpleunion-space/ai-skills/.github/workflows/release.yaml",
                "--source-ref",
                "refs/tags/v1.0.0",
            ]
