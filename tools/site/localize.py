"""Localize Material's template context for each generated page."""

from pathlib import PurePosixPath
from urllib.parse import urljoin

from mkdocs.config.defaults import MkDocsConfig
from mkdocs.structure.pages import Page
from mkdocs.utils.templates import TemplateContext


def on_page_context(
    context: TemplateContext,
    *,
    page: Page,
    config: MkDocsConfig,
    **_kwargs: object,
) -> TemplateContext:
    """Set the page language and alternate URLs without changing global config."""
    source = PurePosixPath(page.file.src_uri)
    if source.parts[0] == "ru":
        language = "ru"
        english_source = PurePosixPath(*source.parts[1:])
        alternate_paths = (english_source.with_stem(f"{english_source.stem}_EN"), english_source)
    else:
        language = "en"
        russian_source = PurePosixPath("ru") / source
        alternate_paths = (russian_source.with_stem(source.stem.removesuffix("_EN")),)

    urls = {file.src_uri: file.url for file in context["pages"]}
    counterpart = next(
        (urls[path.as_posix()] for path in alternate_paths if path.as_posix() in urls),
        None,
    )
    alternates = []
    if counterpart is not None:
        english, russian = (page.url, counterpart) if language == "en" else (counterpart, page.url)
        alternates = [
            {
                "name": "English",
                "path": english,
                "link": urljoin(config.site_url, english),
                "lang": "en",
            },
            {
                "name": "Русский",
                "path": russian,
                "link": urljoin(config.site_url, russian),
                "lang": "ru",
            },
        ]
    context["config"] = {
        **config,
        "theme": {**config.theme, "language": language},
        "extra": {**config.extra, "language_switch": alternates},
    }
    return context
