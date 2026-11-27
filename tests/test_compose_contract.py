import fcntl
import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock, call

import pytest
import yaml

from tools.scripts import build, verify, verify_template

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_base_receipt_and_product_verification(tmp_path: Path, capsys) -> None:
    receipt = json.loads((PROJECT_ROOT / "templates.json").read_text(encoding="utf-8"))
    assert receipt["source"] == "release"
    assert receipt["templates"] == [{"profile": "base", "version": "1.0.6"}]
    assert receipt["managedPaths"] == ["make/common.mk", "tools/scripts/run_compose.py"]
    requirements = receipt["contract"]["pathRequirements"]
    assert verify_template.contract_requirements(PROJECT_ROOT) == requirements
    verify_template.validate_requirements(PROJECT_ROOT, requirements)

    for row in requirements:
        if row["status"] == "optional":
            continue
        path = tmp_path / row["path"]
        if row["kind"] == "directory":
            path.mkdir(parents=True, exist_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
    (tmp_path / "templates.json").write_text(json.dumps(receipt), encoding="utf-8")
    verify_template.verify(tmp_path)
    assert "SKIP: Git whitespace check. No Git metadata" in capsys.readouterr().out
    with pytest.raises(ValueError, match=r"Required directory is missing: src/skills"):
        verify.verify(tmp_path)


@pytest.mark.parametrize(
    ("problem", "diagnostic"),
    [
        ("missing", r"Required file is missing: src/templates/skill/CHANGELOG_EN\.md\.tmpl"),
        ("stale", r"CHANGELOG_EN\.md\.tmpl: source-sha256 does not match CHANGELOG\.md\.tmpl"),
    ],
)
def test_verify_requires_a_current_english_changelog_template(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, problem: str, diagnostic: str
) -> None:
    monkeypatch.setattr(verify_template, "verify", lambda _root: None)
    for path in verify.PRODUCT_DIRECTORIES:
        (tmp_path / path).mkdir(parents=True, exist_ok=True)
    for path in verify.PRODUCT_FILES:
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()
    templates = Path("src/templates/skill")
    russian = templates / "CHANGELOG.md.tmpl"
    english = templates / "CHANGELOG_EN.md.tmpl"
    for template in (russian, english):
        (tmp_path / template).write_bytes((PROJECT_ROOT / template).read_bytes())
    verify.verify(tmp_path)

    if problem == "missing":
        (tmp_path / english).unlink()
    else:
        source = tmp_path / russian
        source.write_bytes(source.read_bytes() + b"\n- Another entry.\n")

    with pytest.raises(ValueError, match=diagnostic):
        verify.verify(tmp_path)


@pytest.mark.parametrize("filename", ["SKILL.md.tmpl", "SKILL.ru.md.tmpl"])
def test_verify_requires_both_skill_templates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, filename: str
) -> None:
    monkeypatch.setattr(verify_template, "verify", lambda _root: None)
    for path in verify.PRODUCT_DIRECTORIES:
        (tmp_path / path).mkdir(parents=True, exist_ok=True)
    for path in verify.PRODUCT_FILES:
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()
    template = f"src/templates/skill/{filename}"
    (tmp_path / template).unlink()
    with pytest.raises(ValueError, match="Required file is missing:") as error:
        verify.verify(tmp_path)
    assert template in str(error.value)


def test_base_preflight_ignores_local_state_and_reports_unresolved_tokens(tmp_path: Path) -> None:
    unresolved = "{{" + "PROJECT_NAME" + "}}"
    for directory in (".tmp", "reports", "build", ".codex"):
        ignored = tmp_path / directory
        ignored.mkdir()
        (ignored / "file.txt").write_text(unresolved, encoding="utf-8")
    (tmp_path / ".env").write_text(unresolved, encoding="utf-8")
    workflow = tmp_path / "workflow.yaml"
    workflow.write_text("ref: ${{ github.ref }}\n", encoding="utf-8")
    assert not verify_template.unresolved_paths(tmp_path)
    (tmp_path / "source.txt").write_text(unresolved, encoding="utf-8")
    assert verify_template.unresolved_paths(tmp_path) == ["source.txt"]


def test_base_preflight_checks_staged_and_unstaged_diff(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / ".git").mkdir()
    git_invocation = Mock()
    monkeypatch.setattr(verify_template.shutil, "which", lambda _: "git")
    monkeypatch.setattr(
        verify_template.subprocess,
        "check_output",
        lambda _: f"{tmp_path}\n".encode(),
    )
    monkeypatch.setattr(subprocess, "run", git_invocation)
    verify_template.verify_git(tmp_path)
    command = ["git", "-c", f"safe.directory={tmp_path.as_posix()}", "-C", str(tmp_path)]
    assert git_invocation.call_args_list == [
        call([*command, "diff", "--check"], check=True),
        call([*command, "diff", "--cached", "--check"], check=True),
    ]


@pytest.mark.parametrize(("path", "kind"), [("linked", "directory"), ("linked/file", "file")])
def test_base_preflight_rejects_linked_requirements(tmp_path: Path, path: str, kind: str) -> None:
    directory = tmp_path / "ordinary"
    directory.mkdir()
    (directory / "file").touch()
    (tmp_path / "linked").symlink_to(directory, target_is_directory=True)
    with pytest.raises(ValueError, match=f"Linked path requirement: {path}"):
        verify_template.validate_requirements(
            tmp_path, [{"path": path, "kind": kind, "status": "required"}]
        )


def test_compose_service_commands_and_mounts() -> None:
    for name in ("verify", "tests", "build", "workspace"):
        filename = "compose" if name == "workspace" else name
        payload = yaml.safe_load(
            (PROJECT_ROOT / f"tools/docker/{filename}.yaml").read_text(encoding="utf-8")
        )
        service = payload["services"][name]
        assert service["image"] == "ai-skills-checks"
        assert service["pull_policy"] == "build"
        assert service["build"] == {"context": "../..", "dockerfile": "tools/docker/Dockerfile"}
        if name == "workspace":
            assert service["volumes"] == ["../..:/workspace"]
            assert service["stdin_open"] is True
            assert service["tty"] is True
            continue
        assert service["command"] == ["python", "-m", f"tools.scripts.{name}"]
        assert service["tmpfs"] == ["/tmp"]
        expected = ["../..:/workspace:ro"]
        if name == "build":
            expected.append("../../build:/workspace/build")
        assert service["volumes"] == expected


def test_make_facade_uses_managed_common_contract() -> None:
    makefile = (PROJECT_ROOT / "make/Makefile").read_text(encoding="utf-8")
    common = (PROJECT_ROOT / "make/common.mk").read_text(encoding="utf-8")
    assert "include make/common.mk" in makefile
    assert "RUNTIME_SERVICE := workspace" in makefile
    for target in ("help", "verify", "build", "tests", "up", "down"):
        assert f"\n{target}:" in common
    for target in ("verify", "build", "tests"):
        assert f"tools/scripts/run_compose.py {target}" in common


def test_replacing_local_outputs_preserves_unrelated_files(tmp_path: Path) -> None:
    staging = create_build_dirs(tmp_path)
    (tmp_path / "unrelated.txt").write_text("keep", encoding="utf-8")
    build.replace_outputs(tmp_path, staging)
    assert (tmp_path / "unrelated.txt").read_text(encoding="utf-8") == "keep"
    for name in build.OUTPUTS:
        assert (tmp_path / name / "new").is_file()
        assert not (tmp_path / name / "old").exists()


def test_failed_second_install_restores_both_previous_outputs(tmp_path: Path, monkeypatch) -> None:
    staging = create_build_dirs(tmp_path)
    real_replace = build.os.replace

    def replace(src: Path, dst: Path) -> None:
        if src == staging / "site":
            raise OSError("second install failed")
        real_replace(src, dst)

    monkeypatch.setattr(build.os, "replace", replace)
    with pytest.raises(OSError, match="second install failed"):
        build.replace_outputs(tmp_path, staging)
    for name in build.OUTPUTS:
        assert (tmp_path / name / "old").is_file()
        assert not (tmp_path / name / "new").exists()


def test_next_build_recovers_outputs_after_process_exit(tmp_path: Path) -> None:
    staging = create_build_dirs(tmp_path)
    script = """
import os
import sys
from pathlib import Path
from tools.scripts import build

root, stage = map(Path, sys.argv[1:])
replace = os.replace

def stop_before_second_install(src, dst):
    if src == stage / "site":
        os._exit(69)
    replace(src, dst)

build.os.replace = stop_before_second_install
build.replace_outputs(root, stage)
"""
    run = subprocess.run([sys.executable, "-c", script, str(tmp_path), str(staging)], check=False)
    assert run.returncode == 69
    assert (tmp_path / "catalog/new").is_file()
    assert not (tmp_path / "site").exists()
    assert (tmp_path / build.JOURNAL_NAME).is_file()

    build.recover_outputs(tmp_path)
    for name in build.OUTPUTS:
        assert (tmp_path / name / "old").is_file()
        assert not (tmp_path / name / "new").exists()
    assert not (tmp_path / build.JOURNAL_NAME).exists()
    assert not staging.exists()
    build.replace_outputs(tmp_path, create_build_dirs(tmp_path))
    assert all((tmp_path / name / "new").is_file() for name in build.OUTPUTS)


def test_recovery_cleans_only_owned_orphan_staging(tmp_path: Path) -> None:
    owned = tmp_path / (build.STAGING_PREFIX + "00000001")
    unmarked = tmp_path / (build.STAGING_PREFIX + "00000002")
    linked = tmp_path / (build.STAGING_PREFIX + "00000003")
    for path in (owned, unmarked):
        path.mkdir()
    (owned / build.STAGING_MARKER).write_bytes(build.MARKER_CONTENT)
    (unmarked / "keep").touch()
    linked.symlink_to(unmarked, target_is_directory=True)

    with build.locked_build(tmp_path):
        build.recover_outputs(tmp_path)

    assert not owned.exists()
    assert (unmarked / "keep").is_file()
    assert linked.is_symlink()


def test_catalog_and_site_build_use_the_same_source_snapshot(tmp_path: Path, monkeypatch) -> None:
    skill = tmp_path / "src/skills/example/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("before\n", encoding="utf-8")
    docs = tmp_path / "docs/example.md"
    docs.parent.mkdir()
    docs.write_text("before\n", encoding="utf-8")

    def build_catalog(catalog: Path, output: Path) -> None:
        assert (catalog / "example/SKILL.md").read_text(encoding="utf-8") == "before\n"
        with (tmp_path / "build/.build.lock").open("rb") as lock:
            with pytest.raises(BlockingIOError):
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        output.mkdir()
        skill.write_text("after\n", encoding="utf-8")
        docs.write_text("after\n", encoding="utf-8")

    def build_site(output: Path, *, source_root: Path) -> None:
        for path in (skill, docs):
            assert (source_root / path.relative_to(tmp_path)).read_text(
                encoding="utf-8"
            ) == "before\n"
        output.mkdir()

    monkeypatch.setattr(build, "build_catalog_assets", build_catalog)
    monkeypatch.setattr(build, "build_site", build_site)
    build.build(tmp_path)
    assert all((tmp_path / "build" / name).is_dir() for name in build.OUTPUTS)


def create_build_dirs(root: Path) -> Path:
    staging = root / f"{build.STAGING_PREFIX}test"
    staging.mkdir()
    for name in build.OUTPUTS:
        (root / name).mkdir(exist_ok=True)
        (root / name / "old").touch()
        (staging / name).mkdir()
        (staging / name / "new").touch()
    return staging


def test_wheel_imports_tools_and_includes_site_resources(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    for name in ("pyproject.toml", "README_EN.md"):
        shutil.copyfile(PROJECT_ROOT / name, package / name)
    shutil.copytree(PROJECT_ROOT / "tools", package / "tools")
    wheel_folder = tmp_path / "dist"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-build-isolation",
            "--no-deps",
            "--no-index",
            "--wheel-dir",
            str(wheel_folder),
            str(package),
        ],
        check=True,
    )
    (wheel,) = wheel_folder.glob("*.whl")
    site_packages = tmp_path / "installed"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-deps",
            "--no-index",
            "--target",
            str(site_packages),
            str(wheel),
        ],
        check=True,
    )
    script = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from tools import build_site
from tools.scripts import build, verify
from tools.site import localize
for module in (build_site, build, verify, localize):
    assert Path(module.__file__).is_relative_to(sys.argv[1])
site = Path(build_site.__file__).parent / "site"
assert (site / "mkdocs.yaml").is_file()
assert (site / "overrides" / "main.html").is_file()
"""
    subprocess.run(
        [sys.executable, "-I", "-c", script, str(site_packages)], cwd=tmp_path, check=True
    )
