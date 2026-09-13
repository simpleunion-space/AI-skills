from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).parent.parent
REQUIRED_DIRECTORIES = (
    ".github",
    ".github/workflows",
    "docs",
    "make",
    "src",
    "tests",
    "tools",
    "tools/scripts",
    "tools/docker",
)
REQUIRED_FILES = (
    ".dockerignore",
    ".yamllint",
    "README.md",
    "README_EN.md",
    "AGENTS.md",
    "AGENTS_EN.md",
    "CODESTYLE.md",
    "CODESTYLE_EN.md",
    "AiSkills.code-workspace",
    "make/Makefile",
    "tools/scripts/verify.sh",
    "tools/scripts/verify-template.sh",
    "tools/scripts/build.sh",
    "tools/scripts/tests.sh",
    "tools/docker/Dockerfile",
    "tools/docker/verify.yaml",
    "tools/docker/build.yaml",
    "tools/docker/tests.yaml",
    "tools/docker/compose.yaml",
)


def test_active_compose_contract_is_present() -> None:
    for relative_path in REQUIRED_DIRECTORIES:
        assert (PROJECT_ROOT / relative_path).is_dir(), relative_path
    for relative_path in REQUIRED_FILES:
        assert (PROJECT_ROOT / relative_path).is_file(), relative_path

    dockerfile = (PROJECT_ROOT / "tools/docker/Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.12-slim" in dockerfile
    assert "git shellcheck" in dockerfile
    assert 'pip install --no-cache-dir ".[dev,docs]" yamllint' in dockerfile


def test_compose_services_match_the_complete_base_contract() -> None:
    expected_services = {
        "verify.yaml": ("verify", ["sh", "tools/scripts/verify.sh"]),
        "build.yaml": ("build", ["sh", "tools/scripts/build.sh"]),
        "tests.yaml": ("tests", ["sh", "tools/scripts/tests.sh"]),
    }
    for filename, (service_name, command) in expected_services.items():
        payload = yaml.safe_load((PROJECT_ROOT / "tools/docker" / filename).read_text())
        service = payload["services"][service_name]
        assert service["command"] == command
        assert service["image"] == "ai-skills-checks"
        assert "../..:/workspace:ro" in service["volumes"]
        assert service["build"] == {
            "context": "../..",
            "dockerfile": "tools/docker/Dockerfile",
        }
        assert service["tmpfs"] == ["/tmp"]

    build = yaml.safe_load(
        (PROJECT_ROOT / "tools/docker/build.yaml").read_text(encoding="utf-8"),
    )["services"]["build"]
    assert "../../build:/workspace/build" in build["volumes"]

    workspace = yaml.safe_load(
        (PROJECT_ROOT / "tools/docker/compose.yaml").read_text(encoding="utf-8"),
    )["services"]["workspace"]
    assert workspace["command"] == [
        "sh",
        "-c",
        "trap : TERM INT; sleep infinity & wait",
    ]
    assert workspace["stdin_open"] is True
    assert workspace["tty"] is True
    assert "../..:/workspace" in workspace["volumes"]


def test_scripts_separate_verify_tests_and_active_build() -> None:
    verify_script = (PROJECT_ROOT / "tools/scripts/verify.sh").read_text(encoding="utf-8")
    verify_template = (PROJECT_ROOT / "tools/scripts/verify-template.sh").read_text(
        encoding="utf-8",
    )
    build_script = (PROJECT_ROOT / "tools/scripts/build.sh").read_text(encoding="utf-8")
    tests_script = (PROJECT_ROOT / "tools/scripts/tests.sh").read_text(encoding="utf-8")

    assert "sh tools/scripts/verify-template.sh" in verify_script
    assert "exec sh tools/scripts/verify-template.sh" not in verify_script
    for required_path in (
        "AiSkills.code-workspace",
        "make/Makefile",
        "tools/scripts/build.sh",
        "tools/docker/build.yaml",
        "tools/docker/compose.yaml",
    ):
        assert required_path in verify_template
    assert "Unresolved template tokens found." in verify_template
    assert "git diff --check" in verify_template
    assert "--exclude-dir=build" in verify_template
    for ai_skills_path in (
        ".github",
        "docs",
        "src/skills",
        "src/templates/skill",
        ".dockerignore",
        ".yamllint",
        "pyproject.toml",
        "tools/build_catalog.py",
        "tools/build_release.py",
        "tools/build_site.py",
    ):
        assert ai_skills_path in verify_script
        assert ai_skills_path not in verify_template
    assert "sh tools/scripts/verify.sh" not in tests_script
    for command in (
        "python -m tools.validate_skills src/skills",
        "python -m tools.check_translations",
        "python -m pytest",
        "python -m tools.build_site --output-dir",
        "ruff check .",
        "ruff format --check .",
        "shellcheck -x",
        "yamllint -c .yamllint",
    ):
        assert command in tests_script
    assert "find .github tools src" in tests_script

    for command in (
        "python -m tools.build_catalog",
        "python -m tools.build_site",
        "rm -rf build/catalog build/site",
        'mv "$temporary_root/catalog" build/catalog',
        'mv "$temporary_root/site" build/site',
    ):
        assert command in build_script
    assert "git " not in build_script

    makefile = (PROJECT_ROOT / "make/Makefile").read_text(encoding="utf-8")
    for target, command in (
        ("verify", "tools/docker/verify.yaml run --rm verify"),
        ("build", "tools/docker/build.yaml run --rm build"),
        ("tests", "tools/docker/tests.yaml run --rm tests"),
        ("up", "tools/docker/compose.yaml up -d workspace"),
        ("down", "tools/docker/compose.yaml down"),
    ):
        assert f"{target}:" in makefile
        assert command in makefile
