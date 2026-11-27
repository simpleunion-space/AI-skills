"""Read GitHub release state and mutate only a verified draft."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from http import HTTPStatus
from pathlib import Path
from typing import BinaryIO
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from tools.release_contract import release_asset_names, release_ref


class GitHubError(RuntimeError):
    def __init__(self, status: int, endpoint: str) -> None:
        super().__init__(f"GitHub API returned HTTP {status} for {endpoint}")
        self.status = status


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """Keep credentials on the GitHub API or uploads host."""
        return None


class GitHub:
    def __init__(self, repository: str, token: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repository) or (
            repository.rsplit("/", 1)[-1] in (".", "..")
        ):
            raise ValueError(f"invalid GitHub repository: {repository!r}")
        if not token:
            raise ValueError("GH_TOKEN is required to read GitHub release state")
        self.repository = repository
        self.token = token
        self.opener = build_opener(NoRedirects())

    def request(
        self,
        method: str,
        endpoint: str,
        *,
        json_body: dict | None = None,
        stream: BinaryIO | None = None,
        size: int = 0,
    ):
        """Send a request without exposing credentials or interpreting non-404 errors as absence."""
        headers = self.headers("application/vnd.github+json")
        host = "https://api.github.com"
        data = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if stream is not None:
            host = "https://uploads.github.com"
            data = stream
            headers["Content-Type"] = "application/octet-stream"
            headers["Content-Length"] = str(size)
        request = Request(
            f"{host}/repos/{self.repository}/{endpoint}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with self.opener.open(request, timeout=60) as response:
                return None if response.status == HTTPStatus.NO_CONTENT else json.load(response)
        except HTTPError as error:
            error.close()
            raise GitHubError(error.code, endpoint) from None
        except URLError as error:
            message = f"GitHub API request failed for {endpoint}: {error.reason}"
            raise RuntimeError(message) from None

    def headers(self, accept: str) -> dict[str, str]:
        return {
            "Accept": accept,
            "Authorization": f"Bearer {self.token}",
            "User-Agent": "ai-skills-release",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def download_asset(self, asset_id: int, expected_size: int) -> bytes:
        """Read a small published release asset and keep the API token off download hosts."""
        endpoint = f"releases/assets/{asset_id}"
        request = Request(
            f"https://api.github.com/repos/{self.repository}/{endpoint}",
            headers=self.headers("application/octet-stream"),
        )
        try:
            with self.opener.open(request, timeout=60) as response:
                data = response.read(expected_size + 1)
        except HTTPError as error:
            with error:
                location = error.headers.get("Location", "")
                if error.code != HTTPStatus.FOUND:
                    raise GitHubError(error.code, endpoint) from None
            destination = urlsplit(location)
            if (
                destination.scheme != "https"
                or destination.netloc
                not in {
                    "release-assets.githubusercontent.com",
                    "objects.githubusercontent.com",
                }
                or destination.fragment
            ):
                raise ValueError(f"untrusted GitHub asset download redirect for {asset_id}")
            try:
                with self.opener.open(Request(location), timeout=60) as response:
                    data = response.read(expected_size + 1)
            except HTTPError as download_error:
                download_error.close()
                raise GitHubError(download_error.code, endpoint) from None
            except (OSError, ValueError):
                raise RuntimeError(f"GitHub asset download failed for {asset_id}") from None
        except URLError:
            raise RuntimeError(f"GitHub asset download failed for {asset_id}") from None
        if len(data) != expected_size:
            raise ValueError(f"GitHub asset {asset_id} size does not match its release metadata")
        return data

    def pages(self, endpoint: str):
        """Read all pages so absence is established across the whole collection."""
        page = 1
        while True:
            records = self.request("GET", f"{endpoint}?per_page=100&page={page}")
            if not isinstance(records, list):
                raise ValueError(f"invalid GitHub list response for {endpoint}")
            yield from records
            if len(records) < 100:
                return
            page += 1

    def find_release(self, tag: str) -> dict | None:
        """Find a published release or, after a 404, search for an exact matching draft."""
        try:
            release = self.request("GET", f"releases/tags/{quote(tag, safe='')}")
        except GitHubError as error:
            if error.status != HTTPStatus.NOT_FOUND:
                raise
            # The by-tag endpoint only guarantees published releases.
            matches = [release for release in self.pages("releases") if release["tag_name"] == tag]
            if len(matches) > 1:
                raise ValueError(f"GitHub returned multiple releases for {tag}")
            release = matches[0] if matches else None
        if release is not None and release["tag_name"] != tag:
            raise ValueError(f"GitHub returned a different release tag for {tag}")
        return release

    def create_draft(self, tag: str, notes: Path, prerelease: bool) -> None:
        command = [
            "gh",
            "release",
            "create",
            tag,
            "--repo",
            self.repository,
            "--verify-tag",
            "--draft",
            "--title",
            tag,
            "--notes-file",
            str(notes),
        ]
        if prerelease:
            command.append("--prerelease")
        subprocess.run(command, check=True)

    def verify_manifest_attestation(self, tag: str, data: bytes) -> None:
        """Verify the baseline bytes against the exact release workflow and tag."""
        with tempfile.TemporaryDirectory(prefix="ai-skills-baseline-") as directory:
            path = Path(directory) / release_asset_names(tag)[1]
            path.write_bytes(data)
            command = [
                "gh",
                "attestation",
                "verify",
                str(path),
                "--repo",
                self.repository,
                "--signer-workflow",
                f"{self.repository}/.github/workflows/release.yaml",
                "--source-ref",
                release_ref(tag),
            ]
            try:
                subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
            except (OSError, subprocess.CalledProcessError) as error:
                raise ValueError(
                    f"{tag}: baseline manifest attestation could not be verified"
                ) from error

    def upload_asset(self, release_id: int, path: Path) -> None:
        with path.open("rb") as stream:
            self.request(
                "POST",
                f"releases/{release_id}/assets?name={quote(path.name, safe='')}",
                stream=stream,
                size=path.stat().st_size,
            )
