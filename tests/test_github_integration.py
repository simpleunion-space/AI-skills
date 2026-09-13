"""Check the minimal repository-owned GitHub integration contract."""

from __future__ import annotations

from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).parent.parent
GITHUB_ROOT = PROJECT_ROOT / ".github"
WORKFLOWS_ROOT = GITHUB_ROOT / "workflows"
PAGES_URL = "https://simpleunion-space.github.io/AiSkills/"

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


def read_workflow(filename: str) -> str:
    """Return a workflow as text to preserve GitHub expression syntax."""
    return (WORKFLOWS_ROOT / filename).read_text(encoding="utf-8")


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
    assert pages_payload["permissions"] == {"contents": "read"}
    assert pages_payload["jobs"]["deploy"]["permissions"] == {
        "pages": "write",
        "id-token": "write",
    }

    assert 'tags:\n      - "v*"' in release
    assert "workflow_dispatch:" not in release
    assert "github.ref_name" in release
    for command in (
        "docker compose -f tools/docker/verify.yaml run --rm verify",
        "docker compose -f tools/docker/tests.yaml run --rm tests",
        "docker compose -f tools/docker/build.yaml run --rm build",
    ):
        assert command in release
    assert "semver_tag_pattern=" in release
    assert "Validate release tag" in release
    assert "actions/checkout@v6" in release
    assert release.index("Validate release tag") < release.index("Verify catalog contract")
    assert release.index("Verify catalog contract") < release.index("Run catalog tests")
    assert release.index("Run catalog tests") < release.index("Build local catalog artifacts")


def test_release_workflow_builds_attested_catalog_assets() -> None:
    workflow = read_workflow("release.yaml")
    payload = yaml.safe_load(workflow)

    assert "gh release view" in workflow
    assert "gh release create" in workflow
    assert "--draft" in workflow
    assert "--json isDraft" in workflow
    assert "gh release upload" in workflow
    assert "--clobber" in workflow
    assert "gh release edit" in workflow
    assert "--draft=false" in workflow
    assert "--generate-notes" in workflow
    assert "python -m tools.build_release" in workflow
    assert 'git rev-parse "$RELEASE_TAG^{commit}"' in workflow
    assert 'git archive "${{ steps.source.outputs.commit }}" | tar -x -C release-source' in workflow
    assert "--catalog release-source/src/skills" in workflow
    assert "--commit-timestamp" in workflow
    assert "actions/attest@v4" in workflow
    assert 'subject-path: "release-assets/*"' in workflow
    assert workflow.index("Create or resume draft release") < workflow.index(
        "Build deterministic release assets",
    )
    assert workflow.index("actions/attest@v4") < workflow.index("gh release upload")
    assert payload["permissions"] == {
        "artifact-metadata": "write",
        "attestations": "write",
        "contents": "write",
        "id-token": "write",
    }


def test_pull_request_template_keeps_the_compose_checklist() -> None:
    template = (GITHUB_ROOT / "PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")

    assert "docker compose -f tools/docker/verify.yaml run --rm verify" in template
    assert "docker compose -f tools/docker/tests.yaml run --rm tests" in template
    assert "docker compose -f tools/docker/build.yaml run --rm build" in template
    assert "# Pull request / Запрос на слияние" in template
    assert "## Shared checklist / Общая проверка" in template
    assert "## AiSkills checklist / Проверка AiSkills" in template
    assert "Skills remain canonical only in `src/skills`" in template
    assert "Changed Russian Markdown" in template


def test_issue_forms_are_the_only_structured_feedback_channel() -> None:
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
        safety = fields["safe-data"]
        assert safety["type"] == "checkboxes"
        assert safety["attributes"]["options"][0]["required"] is True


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
    assert "GitHub Actions **Re-run**" in github_guide
    assert "draft Release" in github_guide
    assert "gh attestation verify" in github_guide
    assert ".github/workflows/release.yaml" in github_guide
    assert "## Issues" in github_guide
    assert "labels" in github_guide
    assert "workflow" in github_guide
