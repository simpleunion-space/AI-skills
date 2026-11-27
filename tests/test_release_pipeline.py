from __future__ import annotations

import hashlib
import io
import json
import subprocess
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote
from zipfile import ZipFile, ZipInfo

import pytest
from changelog_fixtures import write_changelog_pair, write_skill_changelogs

from tools import github_release_api, release_contract, release_pipeline
from tools.build_release import build_release_assets
from tools.github_release_api import GitHub, GitHubError
from tools.release_contract import release_asset_names, release_ref
from tools.skill_archive import write_checksums

TAG = "v2.0.0-rc.3+build.7"


@pytest.fixture(autouse=True)
def git_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    calls = []

    def run(*arguments: str) -> bytes:
        calls.append(arguments)
        if arguments[0] == "rev-list":
            return b"0\n"
        assert arguments[0] == "fetch", arguments
        return b""

    monkeypatch.setattr(release_pipeline, "git", run)
    return calls


class FakeGitHub(GitHub):
    def __init__(self) -> None:
        self.lookup_status = 404
        self.release: dict | None = None
        self.releases: list[dict] = []
        self.assets: list[dict] = []
        self.baseline_assets: dict[int, tuple[dict, bytes]] = {}
        self.attestations: list[tuple[str, bytes]] = []
        self.reject_attestation = False
        self.corrupt_upload = False
        self.requests: list[tuple[str, str]] = []
        self.mutations: list[tuple[str, object]] = []
        self.next_asset_id = 100

    def request(self, method, endpoint, *, json_body=None, stream=None, size=0):
        self.requests.append((method, endpoint))
        if endpoint.startswith("releases/tags/"):
            tag = unquote(endpoint.split("/")[-1])
            records = ([self.release] if self.release else []) + self.releases
            for record in records:
                if record["tag_name"] == tag and record["draft"] is False:
                    return dict(record)
            raise GitHubError(self.lookup_status, endpoint)
        if endpoint == "releases?per_page=100&page=1":
            records = ([self.release] if self.release else []) + self.releases
            return [dict(record) for record in records]
        if endpoint == "releases/42" and method == "GET":
            assert self.release is not None
            return dict(self.release)
        if endpoint == "releases/42" and method == "PATCH":
            assert self.release is not None and self.release["draft"] is True
            self.mutations.append(("publish", json_body))
            self.release.update(json_body)
            return self.release
        if "/assets?per_page=100&page=" in endpoint:
            parts = endpoint.split("/")
            release_id = int(parts[1])
            page = int(endpoint.partition("&page=")[2])
            if release_id in self.baseline_assets:
                return [self.baseline_assets[release_id][0]] if page == 1 else []
            assert release_id == 42
            return [dict(asset) for asset in self.assets[(page - 1) * 100 : page * 100]]
        if endpoint.startswith("releases/assets/") and method == "DELETE":
            asset_id = int(endpoint.split("/")[-1])
            self.mutations.append(("delete", asset_id))
            self.assets = [asset for asset in self.assets if asset["id"] != asset_id]
            return None
        if method == "POST" and endpoint.startswith("releases/42/assets?name="):
            name = unquote(endpoint.partition("=")[2])
            data = stream.read()
            assert size == len(data)
            digest = "sha256:" + hashlib.sha256(data).hexdigest()
            if self.corrupt_upload:
                digest = "sha256:" + "f" * 64
            self.mutations.append(("upload", name))
            self.assets.append(asset(self.next_asset_id, name, digest))
            self.next_asset_id += 1
            return self.assets[-1]
        raise AssertionError((method, endpoint))

    def create_draft(self, tag: str, notes: Path, prerelease: bool) -> None:
        assert self.release is None
        body = notes.read_text(encoding="utf-8")
        self.mutations.append(("create", (tag, body, prerelease)))
        self.release = release(tag, draft=True)

    def download_asset(self, asset_id: int, expected_size: int) -> bytes:
        for metadata, contents in self.baseline_assets.values():
            if metadata["id"] == asset_id:
                assert metadata["size"] == expected_size
                return contents
        raise AssertionError(f"Unknown asset {asset_id}")

    def verify_manifest_attestation(self, tag: str, data: bytes) -> None:
        self.attestations.append((tag, data))
        if self.reject_attestation:
            raise ValueError(f"{tag}: baseline manifest attestation could not be verified")


def release(
    tag: str,
    *,
    number: int = 42,
    draft: bool = False,
    published_at: str = "2026-01-01",
    prerelease: bool = False,
) -> dict:
    return {
        "id": number,
        "tag_name": tag,
        "draft": draft,
        "published_at": None if draft else published_at,
        "prerelease": prerelease,
    }


def asset(number: int, name: str, digest: str, *, state: str = "uploaded") -> dict:
    return {"id": number, "name": name, "digest": digest, "state": state}


def write_payload(root: Path, tag: str = TAG) -> None:
    write_skill(root / "catalog", "example", "7.0.0")
    build_release_assets(root / "catalog", root / "assets", tag, 1795000000)
    (root / "release-notes.md").write_text("Verified notes\n", encoding="utf-8")
    (root / "baseline.json").write_text("null\n", encoding="utf-8")


def write_skill(catalog: Path, name: str, version: str) -> None:
    directory = catalog / name
    directory.mkdir(parents=True)
    skill = (
        f"---\nname: {name}\ndescription: Help with plain tasks.\n"
        f'metadata:\n  version: "{version}"\n---\n\n# Plain skill\n\nUse for plain tasks.\n'
    )
    (directory / "SKILL.md").write_text(skill, encoding="utf-8", newline="\n")
    write_skill_changelogs(directory, version)


def add_baseline(api: FakeGitHub, root: Path) -> release_pipeline.Baseline:
    tag = "v1.0.0"
    write_skill(root / "catalog", "plain-skill", "3.0.0")
    contents = build_release_assets(
        root / "catalog", root / "assets", tag, 1795000000
    ).manifest.read_bytes()
    digest = f"sha256:{hashlib.sha256(contents).hexdigest()}"
    api.releases = [release(tag, number=41)]
    metadata = asset(101, release_asset_names(tag)[1], digest)
    api.baseline_assets[41] = ({**metadata, "size": len(contents)}, contents)
    return release_pipeline.Baseline(tag, digest, {"plain-skill": "3.0.0"})


def asset_paths(root: Path, tag: str = TAG) -> tuple[Path, Path, Path]:
    archive, manifest, sums = (root / "assets" / name for name in release_asset_names(tag))
    return archive, manifest, sums


@pytest.mark.parametrize("tag", [TAG, "v2.0.0+build-A.7"])
def test_new_draft_and_prerelease_flag(tmp_path: Path, tag: str, git_calls) -> None:
    write_payload(tmp_path, tag)
    api = FakeGitHub()
    is_prerelease = tag == TAG

    release_pipeline.publish(api, tag, tmp_path)

    assert api.mutations[0] == ("create", (tag, "Verified notes\n", is_prerelease))
    assert api.mutations[1:-1] == [("upload", name) for name in release_asset_names(tag)]
    assert api.mutations[-1] == (
        "publish",
        {
            "body": "Verified notes\n",
            "draft": False,
            "name": tag,
            "prerelease": is_prerelease,
            "make_latest": "false" if is_prerelease else "true",
        },
    )
    ref = release_ref(tag)
    assert git_calls == [
        ("rev-list", "--count", f"HEAD...{ref}", "--"),
        ("fetch", "--no-tags", "--no-write-fetch-head", "origin", f"{ref}:{ref}"),
        ("fetch", "--no-tags", "--no-write-fetch-head", "origin", f"{ref}:{ref}"),
    ]


def test_reuses_draft_and_reconciles_only_incorrect_assets(tmp_path: Path) -> None:
    write_payload(tmp_path)
    api = FakeGitHub()
    api.release = release(TAG, draft=True)
    archive, manifest, sums = release_asset_names(TAG)
    expected = release_pipeline.read_payload(TAG, tmp_path).digests
    api.assets = [
        asset(1, archive, expected[archive]),
        asset(2, manifest, "sha256:wrong"),
        asset(3, "unexpected-file.txt", "sha256:wrong"),
        asset(4, sums, expected[sums], state="starter"),
    ]

    release_pipeline.publish(api, TAG, tmp_path)

    assert api.mutations[:-1] == [
        ("delete", 2),
        ("delete", 3),
        ("delete", 4),
        ("upload", manifest),
        ("upload", sums),
    ]
    assert api.mutations[-1][0] == "publish"
    assert api.assets[0]["id"] == 1


def test_failed_digest_verification_leaves_draft_for_rerun(tmp_path: Path) -> None:
    write_payload(tmp_path)
    api = FakeGitHub()
    api.corrupt_upload = True

    with pytest.raises(ValueError, match="expected names and SHA-256"):
        release_pipeline.publish(api, TAG, tmp_path)
    assert api.release and api.release["draft"] is True

    api.corrupt_upload = False
    release_pipeline.publish(api, TAG, tmp_path)

    assert api.release and api.release["draft"] is False
    assert [action for action, _ in api.mutations].count("create") == 1
    assert [action for action, _ in api.mutations].count("publish") == 1


def test_draft_removes_stale_assets_across_all_pages(tmp_path: Path) -> None:
    write_payload(tmp_path)
    api = FakeGitHub()
    api.release = release(TAG, draft=True)
    api.assets = [asset(number, f"stale-{number}", "wrong") for number in range(1000, 1101)]

    release_pipeline.publish(api, TAG, tmp_path)

    assert [action for action, _ in api.mutations].count("delete") == 101
    assert api.mutations[-1][0] == "publish"


@pytest.mark.parametrize("status", [403, 429, 500])
def test_release_api_failure_aborts_without_creation(tmp_path: Path, status: int) -> None:
    write_payload(tmp_path)
    api = FakeGitHub()
    api.lookup_status = status

    with pytest.raises(GitHubError, match=f"HTTP {status}"):
        release_pipeline.publish(api, TAG, tmp_path)
    assert not api.mutations


def test_published_release_never_changes(tmp_path: Path) -> None:
    write_payload(tmp_path)
    api = FakeGitHub()
    api.release = release(TAG)

    with pytest.raises(ValueError, match="published release cannot be changed"):
        release_pipeline.publish(api, TAG, tmp_path)
    assert not api.mutations


def test_remote_tag_moving_while_uploading_prevents_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_calls
) -> None:
    write_payload(tmp_path)
    api = FakeGitHub()
    original_git = release_pipeline.git

    def git(*args: str) -> bytes:
        if args[0] == "fetch" and any(call[0] == "fetch" for call in git_calls):
            raise subprocess.CalledProcessError(1, args)
        return original_git(*args)

    monkeypatch.setattr(release_pipeline, "git", git)
    with pytest.raises(ValueError, match="could not confirm unchanged remote release tag"):
        release_pipeline.publish(api, TAG, tmp_path)
    assert api.release and api.release["draft"] is True
    assert not any(action == "publish" for action, _ in api.mutations)


def test_wrong_ref_and_wrong_checkout_cannot_pass_source_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = FakeGitHub()
    with pytest.raises(ValueError, match="expected tag event"):
        release_pipeline.verify_source(api, TAG, f"refs/heads/{TAG}")
    release_pipeline.verify_source(api, TAG, release_ref(TAG))

    monkeypatch.setattr(release_pipeline, "git", lambda *_: b"1\n")
    with pytest.raises(ValueError, match="checkout must match the release tag"):
        release_pipeline.verify_source(api, TAG, release_ref(TAG))


def test_baseline_uses_distance_through_both_merge_parents(monkeypatch: pytest.MonkeyPatch) -> None:
    api = FakeGitHub()
    api.releases = [
        release("v1.6.0", published_at="2026-03-01"),
        release("v1.0.0", published_at="2026-08-01"),
        release("v1.9.0", draft=True),
        release("v1.1.0", published_at="2026-01-01"),
    ]
    commits = {"v1.6.0": b"unreachable", "v1.0.0": b"ancestor", "v1.1.0": b"right"}

    def git(*args: str) -> bytes:
        if args[:3] == ("rev-parse", "--verify", "--quiet"):
            return commits[args[3].removeprefix("refs/tags/").removesuffix("^{commit}")] + b"\n"
        assert args == ("rev-list", "--parents", release_ref(TAG), "--")
        # A topological walk may finish the left branch before visiting the right parent.
        return b"merge left right\nleft ancestor\nancestor root\nright root\nroot\n"

    monkeypatch.setattr(release_pipeline, "git", git)
    assert release_pipeline.previous_baseline(api, TAG) == "v1.1.0"


def test_baseline_breaks_ties_by_publication_time_then_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    api = FakeGitHub()
    api.releases = [
        release("v1.0.0", published_at="2026-04-01"),
        release("v1.9.0", published_at="2026-01-01"),
        release("v1.2.0", published_at="2026-04-01"),
    ]

    def git(*args: str) -> bytes:
        if args[0] == "rev-parse":
            return b"parent\n"
        assert args == ("rev-list", "--parents", release_ref(TAG), "--")
        return b"current parent\nparent\n"

    monkeypatch.setattr(release_pipeline, "git", git)
    assert release_pipeline.previous_baseline(api, TAG) == "v1.2.0"


def test_missing_published_tag_names_the_release(monkeypatch: pytest.MonkeyPatch) -> None:
    api = FakeGitHub()
    api.releases = [release("v1.0.0")]

    def git(*args: str) -> bytes:
        assert args == ("rev-parse", "--verify", "--quiet", "refs/tags/v1.0.0^{commit}")
        raise subprocess.CalledProcessError(1, args)

    monkeypatch.setattr(release_pipeline, "git", git)
    with pytest.raises(ValueError, match=r"v1\.0\.0: published baseline tag is missing"):
        release_pipeline.previous_baseline(api, TAG)


@pytest.mark.parametrize(
    ("current", "previous", "prerelease", "expected"),
    [
        ("v1.9.0", "v1.10.0", False, False),
        ("v1.10.0", "v1.9.0", False, True),
        ("v1.10.0+build.2", "v1.10.0+build.1", False, False),
        ("v1.10.0-rc.1", "v1.9.0", False, False),
        ("v1.10.0", "v2.0.0-rc.1", True, True),
        ("v1.10.0", "v2.0.0", True, True),
    ],
)
def test_latest_uses_highest_stable_semver(
    current: str, previous: str, prerelease: bool, expected: bool
) -> None:
    api = FakeGitHub()
    api.releases = [release(previous, prerelease=prerelease), release("v3.0.0", draft=True)]
    assert release_pipeline.should_make_latest(api, current) is expected


def test_stale_baseline_from_build_cannot_mutate_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_payload(tmp_path)
    api = FakeGitHub()
    monkeypatch.setattr(
        release_pipeline,
        "read_baseline",
        lambda *_: release_pipeline.Baseline("v1.1.0", "sha256:" + "f" * 64, {"example": "7.0.0"}),
    )

    with pytest.raises(ValueError, match="changed since the build"):
        release_pipeline.publish(api, TAG, tmp_path)
    assert not api.mutations


def test_artifact_tampering_is_detected_before_draft_creation(tmp_path: Path) -> None:
    write_payload(tmp_path)
    archive = release_asset_names(TAG)[0]
    (tmp_path / "assets" / archive).write_bytes(b"tampered")
    api = FakeGitHub()

    with pytest.raises(ValueError, match="SHA256SUMS does not match"):
        release_pipeline.publish(api, TAG, tmp_path)
    assert not api.mutations


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("version", "8.0.0", "frontmatter does not match manifest"),
        ("description", "A different description.", "frontmatter does not match manifest"),
        ("content_sha256", "0" * 64, "content SHA-256 does not match manifest"),
    ],
)
def test_semantic_manifest_mismatch_rejected_with_valid_outer_checksums(
    tmp_path: Path, field: str, value: str, message: str
) -> None:
    write_payload(tmp_path)
    archive, manifest, sums = asset_paths(tmp_path)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["skills"][0][field] = value
    manifest.write_text(json.dumps(data), encoding="utf-8")
    write_checksums(sums, (archive, manifest))

    with pytest.raises(ValueError, match=message):
        release_pipeline.read_payload(TAG, tmp_path)


@pytest.mark.parametrize(
    ("path", "message"),
    [
        ("skills/unknown/file.txt", "unexpected release ZIP entry"),
        ("skills/example/../file.txt", "nonportable path component"),
        ("skills/example/CHANGELOG.md/file.txt", "release ZIP path collision"),
        ("skills/example/Changelog.md", "release ZIP path collision"),
    ],
)
def test_noncanonical_zip_path_rejected_with_valid_outer_checksums(
    tmp_path: Path, path: str, message: str
) -> None:
    write_payload(tmp_path)
    archive, manifest, sums = asset_paths(tmp_path)
    member = ZipInfo(path)
    member.create_system = 3
    member.external_attr = 0o100644 << 16
    with ZipFile(archive, "a") as package:
        package.writestr(member, b"unexpected")
    write_checksums(sums, (archive, manifest))

    with pytest.raises(ValueError, match=message):
        release_pipeline.read_payload(TAG, tmp_path)


def test_draft_creation_reuses_github_cli_tag_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(
        github_release_api.subprocess, "run", lambda command, *, check: calls.append(command)
    )

    GitHub("owner/repo", "test-token").create_draft(TAG, tmp_path / "notes.md", True)

    assert calls[0][:4] == ["gh", "release", "create", TAG]
    assert {"--verify-tag", "--draft", "--notes-file", "--prerelease"} <= set(calls[0])
    assert "--target" not in calls[0]


@pytest.mark.parametrize("removed_history", [None, "catalog", "skill"])
def test_prepare_uses_exact_tagged_files_and_preserves_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, removed_history: str | None
) -> None:
    source = tmp_path / "source"
    previous_source = tmp_path / "previous-source"
    skill = source / "src/skills/plain-skill"
    write_skill(source / "src/skills", "plain-skill", "3.1.0")
    write_skill(previous_source / "src/skills", "plain-skill", "3.0.0")

    attributes = skill / ".gitattributes"
    attributes.write_text("hidden.txt export-ignore\nliteral.txt export-subst\n", encoding="utf-8")
    (skill / "hidden.txt").write_bytes(b"tracked blob\r\n")
    (skill / "literal.txt").write_bytes(b"$Format:%H$\n")
    if removed_history != "skill":
        write_changelog_pair(
            skill,
            "# История изменений\n\n## 3.1.0\n\n### Добавлено\n\n- Вторая возможность.\n\n"
            "## 3.0.0\n\n### Добавлено\n\n- Добавлена возможность.\n",
            "# Changelog\n\n## 3.1.0\n\n### Added\n\n- Add a second capability.\n\n"
            "## 3.0.0\n\n### Added\n\n- Add a capability.\n",
        )

    tick = chr(96)
    record = f"- {tick}plain-skill{tick} {tick}3.0.0{tick} → {tick}3.1.0{tick}"
    old_record = f"- {tick}plain-skill{tick} {tick}3.0.0{tick}\n"
    previous_russian = f"## 1.0.0\n\n### Добавлено\n\n{old_record}"
    previous_english = f"## 1.0.0\n\n### Added\n\n{old_record}"
    write_changelog_pair(
        previous_source,
        f"# История изменений\n\n{previous_russian}",
        f"# Changelog\n\n{previous_english}",
    )
    saved = removed_history != "catalog"
    write_changelog_pair(
        source,
        f"# История изменений\n\n## {TAG[1:]}\n\n### Изменено\n\n{record}\n\n"
        + (previous_russian if saved else ""),
        f"# Changelog\n\n## {TAG[1:]}\n\n### Changed\n\n{record}\n\n"
        + (previous_english if saved else ""),
    )
    api = FakeGitHub()
    baseline = add_baseline(api, tmp_path / "previous")
    previous_ref = release_ref(baseline.tag)
    ref = release_ref(TAG)
    commands = {
        ("rev-list", "--count", f"HEAD...{ref}", "--"): b"0\n",
        ("rev-parse", "--verify", "--quiet", f"{previous_ref}^{{commit}}"): b"ancestor\n",
        ("rev-list", "--parents", ref, "--"): b"current ancestor\nancestor\n",
        ("show", "-s", "--format=%ct", f"{ref}^{{commit}}"): b"1795000000\n",
    }
    tagged_sources = {previous_ref: previous_source, ref: source}

    def git(*args: str) -> bytes:
        if args[:3] == ("ls-tree", "-rz", "--full-tree"):
            assert args[4:] == ("--", "CHANGELOG.md", "CHANGELOG_EN.md", "src/skills")
            directory = tagged_sources[args[3]]
            return b"".join(
                b"100644 blob stored-object\t"
                + path.relative_to(directory).as_posix().encode()
                + b"\0"
                for path in sorted(directory.rglob("*"))
                if path.is_file()
            )
        if args[:2] == ("cat-file", "blob"):
            source_ref, name = args[2].split(":", 1)
            return (tagged_sources[source_ref] / name).read_bytes()
        return commands[args]

    monkeypatch.setattr(release_pipeline, "git", git)
    output = tmp_path / "payload"

    if removed_history is not None:
        with pytest.raises(ValueError, match=r"(history|1\.0\.0|3\.0\.0)"):
            release_pipeline.prepare_payload(api, TAG, output)
        assert not api.mutations
        return

    release_pipeline.prepare_payload(api, TAG, output)

    payload = release_pipeline.read_payload(TAG, output)
    assert payload.baseline == baseline
    assert api.attestations == [(baseline.tag, api.baseline_assets[41][1])]
    notes = payload.notes_file.read_text(encoding="utf-8")
    assert f"### Изменено\n\n{record}" in notes
    assert f"### Changed\n\n{record}" in notes
    assert set(payload.assets) == set(release_asset_names(TAG))
    with ZipFile(payload.assets[release_asset_names(TAG)[0]]) as archive:
        assert archive.read("skills/plain-skill/hidden.txt") == b"tracked blob\r\n"
        assert archive.read("skills/plain-skill/literal.txt") == b"$Format:%H$\n"
    assert not api.mutations


def test_tag_materialization_rejects_non_regular_git_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def git(*args: str) -> bytes:
        assert args[0] == "ls-tree"
        return b"120000 blob object\tsrc/skills/plain-skill/link\0"

    monkeypatch.setattr(release_pipeline, "git", git)
    with pytest.raises(ValueError, match="expected a regular Git blob"):
        release_pipeline.materialize_tag(TAG, tmp_path / "source")


def test_baseline_requires_matching_asset_digest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = FakeGitHub()
    add_baseline(api, tmp_path)
    metadata, contents = api.baseline_assets[41]
    api.baseline_assets[41] = (metadata, b" " + contents[1:])
    monkeypatch.setattr(release_pipeline, "previous_baseline", lambda *_: "v1.0.0")

    with pytest.raises(ValueError, match="baseline manifest SHA-256 does not match"):
        release_pipeline.read_baseline(api, TAG)
    assert not api.attestations


def test_baseline_requires_attestation_for_exact_manifest_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = FakeGitHub()
    add_baseline(api, tmp_path)
    api.reject_attestation = True
    monkeypatch.setattr(release_pipeline, "previous_baseline", lambda *_: "v1.0.0")

    with pytest.raises(ValueError, match="baseline manifest attestation could not be verified"):
        release_pipeline.read_baseline(api, TAG)
    assert api.attestations == [("v1.0.0", api.baseline_assets[41][1])]


def test_attestation_command_checks_exact_repository_workflow_and_tag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = GitHub("owner/repo", "test-token")
    observed_paths = []

    def run(command, *, check, stdout):
        assert check and stdout == subprocess.DEVNULL
        assert command[:3] == ["gh", "attestation", "verify"]
        path = Path(command[3])
        assert path.name == release_asset_names(TAG)[1]
        assert path.read_bytes() == b"manifest contents"
        observed_paths.append(path)
        assert command[4:] == [
            "--repo",
            "owner/repo",
            "--signer-workflow",
            "owner/repo/.github/workflows/release.yaml",
            "--source-ref",
            release_ref(TAG),
        ]

    monkeypatch.setattr(github_release_api.subprocess, "run", run)
    api.verify_manifest_attestation(TAG, b"manifest contents")
    assert len(observed_paths) == 1
    assert not observed_paths[0].exists()


def test_manifest_limit_applies_to_packaging_and_both_verification_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = FakeGitHub()
    add_baseline(api, tmp_path / "previous")
    write_payload(tmp_path / "payload")
    monkeypatch.setattr(release_pipeline, "previous_baseline", lambda *_: "v1.0.0")
    monkeypatch.setattr(release_contract, "MAX_RELEASE_MANIFEST_SIZE", 32)

    with pytest.raises(ValueError, match="invalid baseline manifest asset metadata"):
        release_pipeline.read_baseline(api, TAG)
    assert not api.attestations
    with pytest.raises(ValueError, match="release manifest exceeds the supported size"):
        release_pipeline.read_payload(TAG, tmp_path / "payload")
    with pytest.raises(ValueError, match="release manifest exceeds the supported size"):
        build_release_assets(tmp_path / "payload/catalog", tmp_path / "oversized", TAG, 1795000000)


@pytest.mark.parametrize(
    ("location", "trusted"),
    [
        ("https://release-assets.githubusercontent.com/download?ticket=temporary", True),
        ("https://unrelated.example/download", False),
    ],
)
def test_asset_download_does_not_forward_github_token(
    monkeypatch: pytest.MonkeyPatch, location: str, trusted: bool
) -> None:
    api = GitHub("owner/repo", "test-token")
    requests = []

    def open_request(request, *, timeout):
        requests.append(request)
        if len(requests) == 1:
            raise HTTPError(request.full_url, 302, "Found", {"Location": location}, io.BytesIO())
        return io.BytesIO(b"contents")

    monkeypatch.setattr(api.opener, "open", open_request)
    if trusted:
        assert api.download_asset(101, 8) == b"contents"
        assert requests[1].full_url == location
        assert requests[1].get_header("Authorization") is None
    else:
        with pytest.raises(ValueError, match="untrusted GitHub asset download redirect"):
            api.download_asset(101, 8)
        assert len(requests) == 1
    assert requests[0].full_url == "https://api.github.com/repos/owner/repo/releases/assets/101"
    assert requests[0].get_header("Accept") == "application/octet-stream"
    assert requests[0].get_header("Authorization") == "Bearer test-token"


def test_asset_download_checks_response_size(monkeypatch: pytest.MonkeyPatch) -> None:
    api = GitHub("owner/repo", "test-token")
    monkeypatch.setattr(api.opener, "open", lambda *_, **__: io.BytesIO(b"too many bytes"))

    with pytest.raises(ValueError, match="size does not match"):
        api.download_asset(101, 1)
