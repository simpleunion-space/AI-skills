"""Check the minimal repository-owned GitHub integration contract."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).parent.parent
GITHUB_ROOT = PROJECT_ROOT / ".github"
WORKFLOWS_ROOT = GITHUB_ROOT / "workflows"
PAGES_URL = "https://simpleunion-space.github.io/ai-skills/"
GITVERSE_PAGES_URL = "https://simpleunion-space.gitverse.site/ai-skills/"
GITHUB_HOST = "github.server_url == 'https://github.com'"
PR_TEMPLATE = ".github/PULL_REQUEST_TEMPLATE.md"

EXPECTED_WORKFLOWS = {"pages.yaml", "release.yaml"}
REMOVED_GITHUB_PATHS = (
    "dependabot.yml",
    "labels.json",
    "workflows/ci.yaml",
    "workflows/codeql.yaml",
    "workflows/dependency-review.yaml",
    "workflows/label-sync.yaml",
    "workflows/project-item.yaml",
)
ISSUE_FORM_FILENAMES = {"bug.yml", "config.yml", "feature.yml"}
GITVERSE_PAGES_ACTIONS = {
    "gitverse/upload-pages-artifact@v1.0.0",
    "gitverse/deploy-pages@v1.0.0",
}


def read_workflow(filename: str) -> str:
    """Return a workflow as text to preserve GitHub expression syntax."""
    return (WORKFLOWS_ROOT / filename).read_text(encoding="utf-8")


def versioned_image(reference: str) -> bool:
    last_component = reference.rsplit("/", 1)[-1]
    _, _, tag = last_component.partition(":")
    return "@" not in reference and bool(
        re.fullmatch(
            r"latest|v?[0-9]+(?:\.[0-9]+)*(?:-[A-Za-z0-9][A-Za-z0-9._-]*)?", tag or "latest"
        )
    )


def test_external_actions_and_docker_dependencies_use_versions() -> None:
    docker = PROJECT_ROOT / "tools/docker"
    dockerfile = (docker / "Dockerfile").read_text(encoding="utf-8")
    assert "ARG GIT_VERSION=2.56.1" in dockerfile
    assert "git-${GIT_VERSION}.tar.xz" in dockerfile
    assert "ARG GH_CLI_VERSION=2.106.0" in dockerfile
    assert "Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg" in dockerfile
    assert "snapshot-cloudflare.debian.org/archive/debian/" in dockerfile
    assert versioned_image("registry.example:5000/example/image:latest")
    assert versioned_image("registry.example:5000/example/image:v4")
    assert not versioned_image("registry.example:5000/example/image:main")
    assert not versioned_image("example/image:latest@sha256:" + "a" * 64)
    stages = {"scratch"}
    for source, stage in re.findall(
        r"^FROM\s+(?:--platform=\S+\s+)?(\S+)(?:[ \t]+AS[ \t]+(\S+))?",
        dockerfile,
        re.M | re.I,
    ):
        assert source in stages or versioned_image(source), source
        if stage:
            stages.add(stage)
    for path in docker.glob("*.yaml"):
        services = yaml.safe_load(path.read_text(encoding="utf-8"))["services"]
        for service in services.values():
            if "image" in service and "build" not in service:
                assert versioned_image(service["image"]), (path, service["image"])

    seen_exceptions = set()
    for directory in (WORKFLOWS_ROOT, PROJECT_ROOT / ".gitverse/workflows"):
        for path in directory.glob("*.y*ml"):
            workflow = yaml.load(path.read_text(encoding="utf-8"), yaml.BaseLoader)
            for job in workflow["jobs"].values():
                for container in [job.get("container"), *job.get("services", {}).values()]:
                    if isinstance(container, dict):
                        assert versioned_image(container["image"]), (path, container)
                    elif container:
                        assert versioned_image(container), (path, container)
                for step in job["steps"]:
                    action = step.get("uses", "")
                    if action and not action.startswith("./"):
                        if directory != WORKFLOWS_ROOT and action in GITVERSE_PAGES_ACTIONS:
                            seen_exceptions.add(action)
                        else:
                            assert re.fullmatch(r"[^@]+@v\d+", action), (path, action)
                    if "python-version" in step.get("with", {}):
                        assert step["with"]["python-version"] == "3.12.16", path
    assert seen_exceptions == GITVERSE_PAGES_ACTIONS


def test_only_pages_and_tag_release_workflows_remain() -> None:
    workflows = {path.name for path in WORKFLOWS_ROOT.glob("*.y*ml")}
    pages = read_workflow("pages.yaml")
    release = read_workflow("release.yaml")
    pages_payload = yaml.safe_load(pages)

    assert workflows == EXPECTED_WORKFLOWS
    assert "branches:\n      - master" in pages
    assert "workflow_dispatch:" in pages
    assert "Run repository tests" not in pages
    assert "docker compose -f tools/docker/tests.yaml run --rm tests" not in pages
    assert "group: github-pages" in pages
    assert "cancel-in-progress: true" in pages
    assert "actions/configure-pages@v5" in pages
    assert "actions/upload-pages-artifact@v4" in pages
    assert "actions/deploy-pages@v4" in pages
    assert "python -m tools.build_site --platform github --output-dir .tmp/pages" in pages
    for job in ("build", "deploy"):
        assert pages_payload["jobs"][job]["runs-on"] == "ubuntu-24.04"
        assert pages_payload["jobs"][job]["if"] == (
            f"{GITHUB_HOST} && github.ref == 'refs/heads/master'"
        )
    assert pages_payload["permissions"] == {"contents": "read"}
    assert pages_payload["jobs"]["deploy"]["permissions"] == {
        "pages": "write",
        "id-token": "write",
    }

    payload = yaml.load(release, yaml.BaseLoader)
    assert payload["on"] == {"push": {"tags": ["v*"]}}
    assert payload["concurrency"] == {
        "group": "catalog-release",
        "cancel-in-progress": "false",
        "queue": "max",
    }
    assert payload["env"]["RELEASE_TAG"] == "${{ github.ref_name }}"
    assert set(payload["jobs"]) == {"build", "publish"}
    for job in payload["jobs"].values():
        assert job["if"] == f"{GITHUB_HOST} && github.event.deleted == false"
        assert job["runs-on"] == "ubuntu-24.04"

    build = payload["jobs"]["build"]
    commands = [step["run"] for step in build["steps"] if "run" in step]
    first, verify, tests, local_build = commands[:4]
    assert first.startswith("python -m tools.release_pipeline verify-source ")
    assert '--event-ref "$GITHUB_REF"' in first
    assert "github.sha" not in release
    for command, service in ((verify, "verify"), (tests, "tests"), (local_build, "build")):
        assert command == f"docker compose -f tools/docker/{service}.yaml run --rm {service}"


def test_release_transfer_and_attestation_keep_build_read_only() -> None:
    payload = yaml.load(read_workflow("release.yaml"), yaml.BaseLoader)
    assert payload["permissions"] == {"attestations": "read", "contents": "read"}
    build, publish = (payload["jobs"][name] for name in ("build", "publish"))
    assert "permissions" not in build
    assert publish["needs"] == "build"
    assert publish["permissions"] == {
        "artifact-metadata": "write",
        "attestations": "write",
        "contents": "write",
        "id-token": "write",
    }

    checkout = build["steps"][0]
    assert checkout["uses"] == "actions/checkout@v6"
    assert checkout["with"] == {"fetch-depth": "0", "persist-credentials": "false"}
    tagged_checkout = publish["steps"][0]
    assert tagged_checkout["uses"] == checkout["uses"]
    assert tagged_checkout["with"] == checkout["with"]
    assert set(build["outputs"]) == {"artifact-id"}

    package, upload = build["steps"][-2:]
    assert "git archive" not in package["run"]
    assert "python -m tools.release_pipeline prepare" in package["run"]
    assert upload["uses"] == "actions/upload-artifact@v7"
    assert upload["with"]["path"] == ".tmp/release-payload"

    install, download, inspect, attest, publication = publish["steps"][-5:]
    assert install["env"]["GH_CLI_VERSION"] == "2.106.0"
    assert "releases/download/v${GH_CLI_VERSION}" in install["run"]
    assert "sha256sum --check" in install["run"]
    assert "tools/docker/requirements.lock" in install["run"]
    assert download["with"]["artifact-ids"] == "${{ needs.build.outputs.artifact-id }}"
    assert download["uses"] == "actions/download-artifact@v8"
    assert inspect["run"].startswith("python -m tools.release_pipeline inspect ")
    assert attest["uses"] == "actions/attest@v4"
    assert attest["with"]["subject-path"] == ".tmp/release-payload/assets/*"
    assert publication["run"].startswith("python -m tools.release_pipeline publish ")


def test_pull_request_template_keeps_the_compose_checklist() -> None:
    template = (GITHUB_ROOT / "PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")

    assert "docker compose -f tools/docker/verify.yaml run --rm verify" in template
    assert "docker compose -f tools/docker/tests.yaml run --rm tests" in template
    assert "docker compose -f tools/docker/build.yaml run --rm build" in template
    assert "# Pull request / Запрос на слияние" in template
    assert "## Shared checklist / Общая проверка" in template
    assert "## ai-skills checklist / Проверка ai-skills" in template
    assert "Skills remain canonical only in `src/skills`" in template
    assert "Changed Russian Markdown" in template
    assert "`CHANGELOG.md` and `CHANGELOG_EN.md`" in template


def test_github_issues_offer_two_structured_forms() -> None:
    forms_root = GITHUB_ROOT / "ISSUE_TEMPLATE"
    form_names = {path.name for path in forms_root.glob("*.yml")}

    assert form_names == ISSUE_FORM_FILENAMES
    assert yaml.safe_load((forms_root / "config.yml").read_text(encoding="utf-8")) == {
        "blank_issues_enabled": False
    }

    expected_fields = {
        "bug.yml": {"area", "environment", "steps", "expected", "actual", "safe-data"},
        "feature.yml": {
            "area",
            "problem",
            "proposal",
            "acceptance",
            "alternatives",
            "safe-data",
        },
    }
    for filename, expected_ids in expected_fields.items():
        form = yaml.safe_load((forms_root / filename).read_text(encoding="utf-8"))

        assert "/" in form["name"]
        assert "/" in form["description"]
        assert not {"labels", "assignees", "projects"} & form.keys()
        fields = {field.get("id"): field for field in form["body"] if "id" in field}
        assert expected_ids <= fields.keys()
        if filename == "bug.yml":
            environment = fields["environment"]
            assert environment["validations"]["required"] is True
            for value in ("agent", "skill version", "catalog tag", "версию навыка", "тег каталога"):
                assert value in environment["attributes"]["description"]
        safety = fields["safe-data"]
        assert safety["type"] == "checkboxes"
        assert safety["attributes"]["options"][0]["required"] is True


def test_gitverse_pages_build_and_deploy_from_master() -> None:
    workflows = PROJECT_ROOT / ".gitverse" / "workflows"
    assert {path.name for path in workflows.glob("*.y*ml")} == {"pages.yaml"}
    payload = yaml.load((workflows / "pages.yaml").read_text(encoding="utf-8"), yaml.BaseLoader)
    assert payload["on"] == {"push": {"branches": ["master"]}, "workflow_dispatch": ""}

    build, deploy = (payload["jobs"][job] for job in ("build", "deploy"))
    assert build["if"] == deploy["if"] == "gitverse.ref == 'refs/heads/master'"
    assert deploy["needs"] == "build"
    assert any(
        step.get("run") == "python -m tools.build_site --platform gitverse --output-dir .tmp/pages"
        for step in build["steps"]
    )
    assert any(
        step.get("uses") == "gitverse/upload-pages-artifact@v1.0.0"
        and step["with"]["path"] == ".tmp/pages"
        for step in build["steps"]
    )
    assert deploy["steps"][0]["uses"] == "gitverse/deploy-pages@v1.0.0"


def test_readmes_link_to_shared_templates_with_the_github_form_fields() -> None:
    template_root = PROJECT_ROOT / "docs" / "issue-templates"
    templates = {path.stem.lower(): path for path in template_root.glob("*.md")}
    assert set(templates) == {"bug", "feature"}
    for template_type, template in templates.items():
        contents = template.read_text(encoding="utf-8")
        form_path = GITHUB_ROOT / "ISSUE_TEMPLATE" / f"{template_type}.yml"
        form = yaml.safe_load(form_path.read_text(encoding="utf-8"))
        for field in form["body"]:
            if "id" in field:
                assert f"## {field['attributes']['label']}\n" in contents
        assert "- [ ]" in contents

    for file, guide in (("README.md", "hosting.md"), ("README_EN.md", "hosting_EN.md")):
        contents = (PROJECT_ROOT / file).read_text(encoding="utf-8")
        for template in templates.values():
            assert f"]({template.relative_to(PROJECT_ROOT).as_posix()})" in contents
        assert f"]({PR_TEMPLATE})" in contents
        assert f"](docs/{guide})" in contents
        assert PAGES_URL in contents
        assert GITVERSE_PAGES_URL in contents

        hosting = (PROJECT_ROOT / "docs" / guide).read_text(encoding="utf-8")
        for base in ("https://github.com", "https://gitverse.ru"):
            raw_base = f"{base}/simpleunion-space/ai-skills/raw/master"
            for source in (*templates.values(), PROJECT_ROOT / PR_TEMPLATE):
                path = source.relative_to(PROJECT_ROOT).as_posix()
                assert f"]({raw_base}/{path})" in hosting


def test_disabled_github_configuration_and_documents_are_absent() -> None:
    for relative_path in REMOVED_GITHUB_PATHS:
        assert not (GITHUB_ROOT / relative_path).exists(), relative_path

    for relative_path in (
        "CONTRIBUTING.md",
        "CONTRIBUTING_EN.md",
        "SECURITY.md",
        "SECURITY_EN.md",
        "docs/assets/github-social-preview.png",
    ):
        assert not (PROJECT_ROOT / relative_path).exists(), relative_path


def test_public_github_docs_describe_pages_releases_and_issue_forms() -> None:
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    github_guide = (PROJECT_ROOT / "docs" / "github.md").read_text(encoding="utf-8")

    assert PAGES_URL in readme
    assert "GitHub Releases" in readme
    assert "actions/workflows/ci" not in readme
    assert "Issue Forms" in readme
    assert "GitHub Discussions" not in readme
    assert PAGES_URL in github_guide
    assert "workflow_dispatch" not in github_guide
    assert "**Re-run all jobs**" in github_guide
    assert "создаёт или продолжает черновик" in github_guide
    assert "### Добавлено" in github_guide
    assert "## 1.0.0" in github_guide
    assert "по минимальному числу переходов к родителям" in github_guide
    assert "Workflow проверяет SHA-256 предыдущего манифеста" in github_guide
    assert "gh attestation verify" in github_guide
    assert "repo=simpleunion-space/ai-skills" in github_guide
    assert '--signer-workflow "$repo/.github/workflows/release.yaml"' in github_guide
    assert '--source-ref "refs/tags/$tag"' in github_guide
    assert "## Issues" in github_guide
    assert "labels" in github_guide
    assert "workflow" in github_guide
