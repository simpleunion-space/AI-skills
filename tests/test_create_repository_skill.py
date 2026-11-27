import json
import re
import tomllib
from pathlib import Path

from tools.release_contract import SEMVER_PATTERN
from tools.validate_skills import MarkdownDocument, load_catalog

PROJECT_ROOT = Path(__file__).parent.parent
SKILL_ROOT = PROJECT_ROOT / "src" / "skills" / "create-repository"
SKILL_FILE = SKILL_ROOT / "SKILL.md"
REFERENCE = SKILL_ROOT / "references" / "repo-template.md"
NAMES_REFERENCE = SKILL_ROOT / "references" / "dotnet-names.md"
EVALS_PATH = SKILL_ROOT / "evals" / "evals.json"
CONTRACT_PATH = (
    Path(__file__).parent / "fixtures" / "create-repository" / "catalog-contract-v1.0.6.json"
)
# Transcribed from the tagged profile manifests and the generator's named and version tables.
CONTRACT = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
SOURCE_URL = CONTRACT["repository"]
SOURCE_TAG = CONTRACT["tag"]
CATALOG_VERSION = SOURCE_TAG.removeprefix("v")
GENERATOR = CONTRACT["generator"]
PROFILES = CONTRACT["profiles"]


def test_create_repository_skill_has_current_changelogs() -> None:
    skills = load_catalog(PROJECT_ROOT / "src" / "skills")
    skill = next(skill for skill in skills if skill.name == "create-repository")
    for path in (skill.root / "CHANGELOG.md", skill.root / "CHANGELOG_EN.md"):
        document = MarkdownDocument(path.read_text(encoding="utf-8"))
        version = next(title for level, title in document.headings if level == "h2")
        assert version == skill.version


def test_package_declares_its_own_version() -> None:
    package = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert package["project"]["name"] == "ai-skills"
    assert SEMVER_PATTERN.fullmatch(package["project"]["version"])


def test_create_repository_uses_only_the_github_release_tag() -> None:
    skill = SKILL_FILE.read_text(encoding="utf-8")
    reference = REFERENCE.read_text(encoding="utf-8")

    assert set(re.findall(r"https?://[^\s`]+", skill + reference)) == {SOURCE_URL}
    tag_ref = f"refs/tags/{SOURCE_TAG}"
    assert f"git fetch --no-tags origin {tag_ref}:{tag_ref}" in skill
    assert f"git checkout --detach {tag_ref}" in skill
    assert "git remote get-url origin" in skill
    assert "git clone" not in skill and "--branch" not in skill
    assert "VERSION" in skill
    assert f"--catalog-version {CATALOG_VERSION}" in skill
    assert GENERATOR in skill and GENERATOR in reference

    bundle = skill + reference + EVALS_PATH.read_text(encoding="utf-8")
    assert set(re.findall(r"\bv[0-9]+\.[0-9]+\.[0-9]+\b", bundle)) == {SOURCE_TAG}
    assert not re.search(r"\b[0-9a-f]{40}\b", bundle)
    assert "New-RepositoryFromTemplate" not in bundle


def test_reference_covers_release_profiles_and_output() -> None:
    reference = REFERENCE.read_text(encoding="utf-8")

    rows = re.findall(
        r"(?m)^\| `([a-z][a-z0-9-]*)` \| (`[a-z-]+`|—) \| (`[a-z-]+`|—) \| (Yes|No) \|",
        reference,
    )
    assert len(rows) == len(PROFILES)
    documented = {
        profile: {
            "parent": parent.strip("`") if parent != "—" else None,
            "composition": composition.strip("`") if composition != "—" else None,
            "named": named == "Yes",
        }
        for profile, parent, composition, named in rows
    }
    assert documented == PROFILES
    for flag, default in CONTRACT["versions"].items():
        assert re.search(rf"(?m)^\| `{flag}` \| [^\n]*`{re.escape(default)}`", reference)
    assert "templates.json" in reference
    assert "<Name>.code-workspace" in reference
    assert "<Name>.slnx" in reference
    assert "tools/scripts/verify_template.py" in reference


def test_skill_distinguishes_profile_overrides_and_named_components() -> None:
    skill = SKILL_FILE.read_text(encoding="utf-8")
    reference = REFERENCE.read_text(encoding="utf-8")
    assert "single .NET API or Worker in this mode" in skill
    assert "Use named mode for repeated profiles" in skill
    assert "canonical absolute path" in skill
    assert "junctions and other reparse points" in skill
    assert "recorded identities" in skill
    assert "distinct even ignoring case" in reference
    assert "generation.workerappName" in reference
    assert "first library" in reference and "UNITY_EDITOR_IMAGE" in reference


def test_reference_exposes_both_upstream_dotnet_name_sets() -> None:
    reference = REFERENCE.read_text(encoding="utf-8")
    names = NAMES_REFERENCE.read_text(encoding="utf-8")
    namespace_segments, component_names = [
        block.split() for block in re.findall(r"(?m)^\x60{3}text\n(.*?)^\x60{3}$", names, re.S)
    ]
    assert len(namespace_segments) == len(set(namespace_segments)) == 81
    assert len(component_names) == len(set(component_names)) == 144
    assert {"class", "null", "__arglist"} <= set(namespace_segments)
    assert {"lib", "program", "system", "task"} <= set(component_names)
    assert "importer" not in component_names
    assert "^[A-Za-z][A-Za-z0-9._-]*$" in reference
    assert "Accept `Company._Api`. Reject `_Api`" in reference


def test_skill_checks_and_isolates_git_before_adding_remote() -> None:
    skill = SKILL_FILE.read_text(encoding="utf-8")
    reference = REFERENCE.read_text(encoding="utf-8")
    assert skill.index("git init --template") < skill.index("--absolute-git-dir")
    assert skill.index("--git-common-dir --show-toplevel") < skill.index("git remote add")
    assert "before\ninitializing Git, fetching, or writing" in skill
    for variable in (
        "GIT_DIR",
        "GIT_COMMON_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_GLOBAL",
        "GIT_CONFIG_NOSYSTEM=1",
    ):
        assert variable in reference
    assert "case-insensitive" in reference
    assert "isolated environment for the official generator" in reference


def test_evals_enforce_confirmation_and_git_isolation() -> None:
    payload = json.loads(EVALS_PATH.read_text(encoding="utf-8"))
    cases = {case["id"]: case for case in payload["evals"]}
    for identifier in (47, 48, 49, 72, 73):
        expectation = " ".join(cases[identifier]["expectations"])
        assert "Do not run git init, git fetch, or the generator" in expectation
    isolated = " ".join(cases[74]["expectations"])
    assert "inherited GIT_" in isolated
    assert "before git remote add or any fetch" in isolated
    assert "same isolated child environment" in isolated


def test_create_repository_evals_cover_profiles_and_release_outputs() -> None:
    payload = json.loads(EVALS_PATH.read_text(encoding="utf-8"))
    cases = payload["evals"]

    assert payload["skill_name"] == "create-repository"
    assert [case["id"] for case in cases] == list(range(1, len(cases) + 1))
    assert all(case["files"] == [] for case in cases)
    required_fields = ("prompt", "expected_output", "expectations")
    assert all(case[field] for case in cases for field in required_fields)

    windows_profiles = set()
    posix_profiles = set()
    for case in cases:
        expectations = " ".join(case["expectations"])
        if GENERATOR not in expectations:
            continue
        assert "Python 3.12" in expectations
        assert SOURCE_URL in expectations and f"refs/tags/{SOURCE_TAG}" in expectations
        assert f"--catalog-version {CATALOG_VERSION}" in expectations
        assert f"VERSION is {CATALOG_VERSION}" in expectations
        assert "templates.json" in expectations
        assert f"source: release and applied template versions {CATALOG_VERSION}" in expectations
        assert ".code-workspace" in expectations
        assert "Leave the destination without .git." in expectations
        selected = re.search(r"--profile ([a-z][a-z0-9-]*)", expectations)
        if selected and "--with-profile" not in expectations:
            profile = selected.group(1)
            if profile == "net" or profile.startswith("net-"):
                assert ".slnx" in expectations
            if "Windows" in case["prompt"]:
                windows_profiles.add(profile)
            if "Linux" in case["prompt"] or "macOS" in case["prompt"]:
                posix_profiles.add(profile)

    assert windows_profiles == posix_profiles == PROFILES.keys()


def test_create_repository_evals_cover_combinations_and_explicit_parameters() -> None:
    cases = json.loads(EVALS_PATH.read_text(encoding="utf-8"))["evals"]
    positive = [
        " ".join(case["expectations"])
        for case in cases
        if GENERATOR in " ".join(case["expectations"])
    ]

    for flag, net_profile, python_profile in (
        ("--with-profile", "net-library", "python-library"),
        ("--component", "net-apiapp=PublicApi", "python-cliapp=ReportsCli"),
    ):
        for argument in (net_profile, python_profile):
            assert any(flag in case and argument in case for case in positive)

    for flag in (
        "--apiapp-name",
        "--workerapp-name",
        "--dotnet-sdk-version",
        "--target-framework",
        "--python-version",
        "--unity-version",
    ):
        assert any(re.search(rf"Pass .*{flag} [^., ]+", case) for case in positive)


def test_create_repository_evals_cover_exact_tag_and_first_library() -> None:
    cases = json.loads(EVALS_PATH.read_text(encoding="utf-8"))["evals"]
    tag_case = next(case for case in cases if "different histories" in case["prompt"])
    assert f"Fetch only refs/tags/{SOURCE_TAG}" in " ".join(tag_case["expectations"])
    assert GENERATOR in " ".join(tag_case["expectations"])

    named_case = next(case for case in cases if "net-library=Secondary" in case["prompt"])
    assert "Use Primary as the API's referenced library" in named_case["expected_output"]
    assert "UNITY_EDITOR_IMAGE at build time" in " ".join(named_case["expectations"])


def test_create_repository_evals_cover_stops_before_writing() -> None:
    cases = json.loads(EVALS_PATH.read_text(encoding="utf-8"))["evals"]
    checks = {
        "nonempty directory": "Stop before fetching",
        "9Demo": "Stop before fetching",
        "Team.class": "Stop before fetching",
        "net9.0": "Stop before fetching",
        "python-library as an additional profile": "Stop before fetching",
        "python-webapp=reports": "Stop before fetching",
        "existing empty directory": "Stop before fetching",
        "symbolic link": "Stop before fetching",
        "network error": "Stop before generation",
        "no tag with that name": "Stop before generation",
        "VERSION file contains 1.0.5": "Stop before generation",
        "junction to a different directory": "Stop before fetching",
        "--profile net-apiapp and --component": "Stop before fetching",
        "net-cliapp project Demo at /work/Demo and pass --apiapp-name": "Stop before fetching",
        "python-apiapp=Public__Api": "Stop before fetching",
        "Set --apiapp-name Demo.Core": "Stop before fetching",
        "NUL.Tool": "Stop before fetching",
        "parent directory was replaced": "Stop before generation",
        "net-cliapp=Program": "Stop before fetching",
    }
    for trigger, stage in checks.items():
        failures = [case for case in cases if trigger in case["prompt"]]
        assert len(failures) == 1, trigger
        failure = failures[0]
        assert failure["expected_output"].startswith(stage)
        assert any("Do not run the generator" in item for item in failure["expectations"])
