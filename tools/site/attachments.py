"""Publish only the documentation attachments used by rendered pages."""

import unicodedata
from collections.abc import Iterable
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import unquote, urljoin, urlsplit

from jinja2 import Environment
from mkdocs.config.defaults import MkDocsConfig
from mkdocs.exceptions import BuildError
from mkdocs.structure.files import File, Files


class AttachmentLinks(HTMLParser):
    """Collect page-relative targets from actual rendered links and images."""

    def __init__(self, page_url: str) -> None:
        super().__init__()
        self.page_path = "/" + page_url
        self.targets: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attribute = {"a": "href", "img": "src"}.get(tag)
        target = dict(attrs).get(attribute) if attribute else None
        if not target:
            return
        parts = urlsplit(target)
        if not parts.scheme and not parts.netloc and parts.path:
            path = urlsplit(urljoin(self.page_path, target)).path
            self.targets.add(unquote(path.lstrip("/")))


def validate_routes(files: Iterable[File]) -> None:
    """Reject duplicate output routes and file/directory conflicts."""
    destinations: dict[PurePosixPath, File] = {}
    for file in files:
        path = PurePosixPath(unicodedata.normalize("NFC", file.dest_uri).casefold())
        if other := destinations.get(path):
            raise ValueError(
                f"Conflicting Pages route {file.dest_uri}: {other.src_uri} and {file.src_uri}"
            )
        destinations[path] = file
    for path, file in destinations.items():
        for parent in path.parents:
            if other := destinations.get(parent):
                raise ValueError(f"Conflicting Pages paths: {other.src_uri} and {file.src_uri}")


def on_env(_env: Environment, *, config: MkDocsConfig, files: Files) -> None:
    """Filter the resolved attachment list before MkDocs copies its static files."""
    referenced: set[str] = set()
    for file in files.documentation_pages():
        if file.page and file.page.content:
            links = AttachmentLinks(file.url)
            links.feed(file.page.content)
            referenced.update(links.targets)
    for file in list(files):
        if (
            file.src_dir == config.docs_dir
            and file.is_media_file()
            and unquote(file.url) not in referenced
        ):
            files.remove(file)
    try:
        validate_routes(file for file in files if file.inclusion.is_included())
    except ValueError as error:
        raise BuildError(str(error)) from error
