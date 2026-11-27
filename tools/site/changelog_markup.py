"""Render a skill changelog as safe HTML inside its catalog page."""

from collections.abc import Callable
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit
from xml.etree.ElementTree import Element

from markdown import Markdown
from markdown.extensions.toc import slugify_unicode
from markdown.treeprocessors import Treeprocessor

from tools.check_translations import HASH_PATTERN
from tools.validate_skills import EXTERNAL_SCHEMES, HEADING_TAGS, resolve_relative_path


class ChangelogTree(Treeprocessor):
    """Adjust heading levels and rewrite URLs emitted by the Markdown parser."""

    def __init__(self, source_name: str, file_url: Callable[[PurePosixPath, bool], str]) -> None:
        super().__init__()
        self.source_name = source_name
        self.file_url = file_url

    def run(self, root: Element) -> None:
        if len(root) and root[0].tag == "h1":
            root.remove(root[0])

        for element in root.iter():
            if element.tag in HEADING_TAGS:
                element.tag = f"h{min(int(element.tag[1]) + 1, 6)}"
                if anchor := element.get("id"):
                    element.set("id", f"changelog-{anchor}")
            attribute = {"a": "href", "img": "src"}.get(element.tag)
            if attribute is not None and (target := element.get(attribute)) is not None:
                if url := self.rewrite_url(target, raw=element.tag == "img"):
                    element.set(attribute, url)
                else:
                    del element.attrib[attribute]

    def rewrite_url(self, target: str, *, raw: bool) -> str:
        try:
            parts = urlsplit(target)
            if parts.scheme or parts.netloc:
                schemes = {"https", "http"} if raw else EXTERNAL_SCHEMES
                return target if parts.scheme in schemes else ""
            relative = resolve_relative_path(self.source_name, unquote(parts.path))
        except ValueError:
            return ""
        url = self.file_url(PurePosixPath(relative), raw)
        if parts.query:
            url += f"?{parts.query}"
        if parts.fragment:
            url += f"#{parts.fragment}"
        return url


def render_skill_changelog(changelog: Path, file_url: Callable[[PurePosixPath, bool], str]) -> str:
    """Keep Markdown formatting while escaping author-supplied raw HTML."""
    markdown = Markdown(
        extensions=["pymdownx.superfences", "sane_lists", "tables", "toc"],
        extension_configs={"toc": {"slugify": slugify_unicode}},
    )
    markdown.preprocessors.deregister("html_block")
    markdown.inlinePatterns.deregister("html")
    markdown.treeprocessors.register(ChangelogTree(changelog.name, file_url), "changelog", 1)
    source = HASH_PATTERN.sub("", changelog.read_text(encoding="utf-8"), count=1)
    return markdown.convert(source)
