"""Validate and enumerate the canonical files and frontmatter of Agent Skills."""

from __future__ import annotations

import argparse
import codecs
import hashlib
import re
import stat
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from html.parser import HTMLParser
from itertools import pairwise
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

import yaml
from markdown import Markdown
from markdown.extensions.toc import slugify_unicode
from yaml.constructor import ConstructorError
from yaml.nodes import MappingNode

from tools.changelog import SKILL_CHANGE_HEADINGS, changelog_lines, validate_history_order
from tools.check_translations import validate_translation_hash
from tools.release_contract import SEMVER_PATTERN, semver_precedence

ALLOWED_FRONTMATTER_FIELDS = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}
NAME_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
WINDOWS_DEVICE_NAME = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", re.I)
ILLEGAL_PATH_CHARACTERS = frozenset('<>:"/\\|?*')
MARKDOWN_SUFFIXES = {".md", ".markdown"}
EXTERNAL_SCHEMES = {"https", "http", "mailto", "tel"}
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
HIDDEN_TAGS = {"head", "script", "style", "template"}
PLACEHOLDER = re.compile(r"<<FILL_[A-Z][A-Z0-9_]*>>|(?<!\$)\{\{\s*[A-Z][A-Z0-9_]*\s*\}\}")
LOCAL_PATH_COMPONENTS = {
    ".agents",
    ".aws",
    ".azure",
    ".cache",
    ".claude",
    ".codex",
    ".direnv",
    ".docker",
    ".ds_store",
    ".git-credentials",
    ".gnupg",
    ".idea",
    ".mypy_cache",
    ".netrc",
    ".npmrc",
    ".opencode",
    ".pytest_cache",
    ".pypirc",
    ".ruff_cache",
    ".ssh",
    ".tmp",
    ".venv",
    ".vs",
    ".vscode",
    "__pycache__",
    "_netrc",
    "desktop.ini",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "id_rsa",
    "node_modules",
    "thumbs.db",
}
LOCAL_SUFFIXES = (".egg-info", ".key", ".p12", ".pem", ".pfx", ".pyc", ".pyd", ".pyo")
CHANGELOG_LANGUAGES = {"CHANGELOG.md": "ru", "CHANGELOG_EN.md": "en"}


@dataclass(frozen=True)
class Skill:
    """Validated metadata and files shared by the validator, site and packagers."""

    root: Path
    name: str
    description: str
    version: str
    files: tuple[Path, ...]
    skill_file_sha256: bytes


class StringKeyLoader(yaml.SafeLoader):
    """Reject duplicate and non-string YAML keys, including in nested mappings."""

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[str, object]:
        if not isinstance(node, MappingNode):
            return super().construct_mapping(node, deep=deep)
        mapping: dict[str, object] = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str):
                raise ConstructorError(
                    None,
                    None,
                    "YAML mapping keys must be strings",
                    key_node.start_mark,
                )
            if key in mapping:
                raise ConstructorError(
                    None,
                    None,
                    f"duplicate YAML key: {key!r}",
                    key_node.start_mark,
                )
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


class MarkdownDocument(HTMLParser):
    """Collect rendered link targets, anchors and release-note headings."""

    def __init__(self, source: str) -> None:
        super().__init__()
        self.anchors: set[str] = set()
        self.links: list[str] = []
        self.headings: list[tuple[str, str]] = []
        self.has_visible_text = False
        self.hidden_tags: list[str] = []
        self.change_categories: dict[str, list[str]] = defaultdict(list)
        self.change_records: dict[tuple[str, str], list[list[str]]] = defaultdict(list)
        self.list_items: list[list[str]] = []
        self.heading: str = ""
        self.heading_text: list[str] = []
        self.github_anchors: set[str] = set()
        self.section: str = ""
        self.category: str = ""
        self.feed(
            Markdown(
                extensions=["pymdownx.superfences", "toc", "attr_list"],
                extension_configs={"toc": {"slugify": slugify_unicode}},
            ).convert(source),
        )
        self.close()

    def handle_starttag(self, tag: str, attributes: list[tuple[str, str | None]]) -> None:
        if tag in HIDDEN_TAGS:
            self.hidden_tags.append(tag)
        if self.hidden_tags:
            return
        fields = dict(attributes)
        target_field = {"a": "href", "img": "src"}.get(tag, "")
        if target := fields.get(target_field):
            self.links.append(target)
        if anchor := fields.get("id") or (fields.get("name") if tag == "a" else None):
            self.anchors.add(anchor)
        if tag in HEADING_TAGS:
            self.heading = tag
            self.heading_text = []
        if tag == "li":
            parts: list[str] = []
            self.change_records[self.section, self.category].append(parts)
            self.list_items.append(parts)

    def handle_data(self, data: str) -> None:
        if self.hidden_tags:
            return
        if self.heading:
            self.heading_text.append(data)
        for parts in self.list_items:
            parts.append(data)
        if has_visible_text(data):
            self.has_visible_text = True

    def handle_endtag(self, tag: str) -> None:
        if self.hidden_tags:
            if tag == self.hidden_tags[-1]:
                self.hidden_tags.pop()
            return
        if tag == "li" and self.list_items:
            self.list_items.pop()
        if not self.heading or tag != self.heading:
            return
        title = "".join(self.heading_text).strip()
        self.headings.append((self.heading, title))
        self.register_source_anchor(title)
        if tag == "h2":
            self.section = title
            self.category = ""
        elif tag == "h3":
            self.category = title
            self.change_categories[self.section].append(title)
        self.heading = ""

    def register_source_anchor(self, title: str) -> None:
        """Recognize GitHub-style source fragments in addition to the emitted HTML IDs."""
        base = "".join(
            "-" if char == " " else char
            for char in title.lower()
            if char in "_- " or unicodedata.category(char)[0] in "LMN"
        )
        anchor = base
        duplicate = 0
        while anchor in self.github_anchors:
            duplicate += 1
            anchor = f"{base}-{duplicate}"
        self.github_anchors.add(anchor)
        self.anchors.add(anchor)


def has_visible_text(text: str) -> bool:
    return any(not char.isspace() and unicodedata.category(char) != "Cf" for char in text)


def load_catalog(catalog: Path) -> list[Skill]:
    """Load a portable catalog or report every validation error."""
    skills, errors = inspect_catalog(catalog)
    if errors:
        raise ValueError("invalid skill catalog:\n- " + "\n- ".join(errors))
    return skills


def validate_catalog(catalog: Path) -> list[str]:
    """Return all validation errors found in a flat skill catalog."""
    _, errors = inspect_catalog(catalog)
    return errors


def inspect_catalog(catalog: Path) -> tuple[list[Skill], list[str]]:
    try:
        if entry_kind(catalog) != "directory":
            raise FileNotFoundError(catalog)
        entries = list(directory_entries(catalog.absolute()))
    except FileNotFoundError:
        return [], [f"Skill catalog does not exist or is not a directory: {catalog}"]
    except (OSError, ValueError) as error:
        return [], [str(error)]

    skills: list[Skill] = []
    errors: list[str] = []
    for entry, kind in entries:
        if entry.name == ".gitkeep" and kind == "file":
            continue
        if kind != "directory":
            errors.append(f"{entry}: expected a skill directory")
            continue
        try:
            skill, skill_errors = inspect_skill(entry)
        except (OSError, ValueError) as error:
            errors.append(str(error))
            continue
        if skill is not None:
            skills.append(skill)
        errors.extend(skill_errors)
    return skills, errors


def entry_kind(path: Path) -> str:
    """Return the portable type without following symlinks or Windows reparse points."""
    attributes = path.lstat()
    if stat.S_ISLNK(attributes.st_mode) or (
        getattr(attributes, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(
            f"{path}: symbolic links and reparse points (including junctions) are forbidden",
        )
    if stat.S_ISDIR(attributes.st_mode):
        return "directory"
    if stat.S_ISREG(attributes.st_mode):
        return "file"
    raise ValueError(f"{path}: expected a regular file or directory")


def validate_path_component(name: str) -> None:
    """Reject nonportable names and files that should stay local."""
    key = name.casefold()
    if (
        not name
        or name != unicodedata.normalize("NFC", name)
        or not name.isprintable()
        or name.endswith((".", " "))
        or ILLEGAL_PATH_CHARACTERS.intersection(name)
        or WINDOWS_DEVICE_NAME.fullmatch(name.split(".", 1)[0].rstrip(" "))
        or key in {".", "..", ".git"}
    ):
        raise ValueError("nonportable path component")
    if (
        key in LOCAL_PATH_COMPONENTS
        or key.endswith(LOCAL_SUFFIXES)
        or ((key == ".env" or key.startswith(".env.")) and name != ".env.example")
    ):
        raise ValueError("local configuration or cache is forbidden in a skill")


def directory_entries(directory: Path) -> list[tuple[Path, str]]:
    """Check names before opening entries and detect Unicode and case collisions."""
    entries: list[tuple[Path, str]] = []
    names: dict[str, str] = {}
    for entry in sorted(directory.iterdir(), key=lambda item: item.name):
        name = entry.name
        try:
            validate_path_component(name)
        except ValueError as error:
            raise ValueError(f"{entry}: {error}") from error
        key = name.casefold()
        if key in names:
            raise ValueError(f"{entry}: nonportable name collision with {names[key]!r}")
        names[key] = name
        entries.append((entry, entry_kind(entry)))
    return entries


def skill_files(root: Path) -> tuple[Path, ...]:
    files: list[Path] = []
    pending = [root]
    while pending:
        for entry, kind in directory_entries(pending.pop()):
            if kind == "directory":
                pending.append(entry)
            else:
                files.append(entry)
    return tuple(sorted(files, key=lambda path: path.relative_to(root).as_posix()))


def inspect_skill(root: Path) -> tuple[Skill | None, list[str]]:
    files = skill_files(root)
    portable_files = {file.relative_to(root).as_posix(): file for file in files}
    skill_file = portable_files.get("SKILL.md")
    if skill_file is None:
        return None, [f"{root}: missing required SKILL.md"]
    skill_file_bytes = skill_file.read_bytes()
    contents = decode_markdown(skill_file, skill_file_bytes)
    frontmatter, body, errors = split_frontmatter(skill_file, contents)
    if frontmatter is None or body is None:
        return None, errors
    errors.extend(validate_frontmatter(root, skill_file, frontmatter))
    documents: dict[str, MarkdownDocument] = {}
    for relative, path in portable_files.items():
        if path.suffix.lower() not in MARKDOWN_SUFFIXES:
            continue
        markdown_body = body if path == skill_file else read_markdown(path)
        if PLACEHOLDER.search(markdown_body):
            errors.append(f"{path}: unresolved template placeholder")
        documents[relative] = (
            skill_changelog_document(path, markdown_body)
            if relative in CHANGELOG_LANGUAGES
            else MarkdownDocument(markdown_body)
        )

    if not documents["SKILL.md"].has_visible_text:
        errors.append(f"{skill_file}: Markdown instruction body must contain visible text")
    for relative, document in documents.items():
        errors.extend(validate_links(portable_files, documents, relative, document))

    openai_file = portable_files.get("agents/openai.yaml")
    if openai_file is not None:
        errors.extend(validate_openai_metadata(openai_file, portable_files))
    elif (root / "agents" / "openai.yaml").is_dir():
        errors.append(f"{root / 'agents/openai.yaml'}: openai.yaml must be a file")

    version = get_skill_version(frontmatter)
    errors.extend(validate_skill_changelogs(root, documents, version))

    if errors:
        return None, errors
    return Skill(
        root=root,
        name=str(frontmatter["name"]),
        description=str(frontmatter["description"]),
        version=version,
        files=files,
        skill_file_sha256=hashlib.sha256(skill_file_bytes).digest(),
    ), []


def read_markdown(path: Path) -> str:
    return decode_markdown(path, path.read_bytes())


def skill_changelog_document(path: Path, source: str) -> MarkdownDocument:
    """Parse visible Markdown while preserving fenced examples for the renderer."""
    return MarkdownDocument("\n".join(line for _, line, _ in changelog_lines(source, path)))


def decode_markdown(path: Path, source: bytes) -> str:
    if source.startswith(codecs.BOM_UTF8):
        raise ValueError(f"{path}: must be UTF-8 encoded without a BOM")
    try:
        contents = source.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{path}: must be UTF-8 encoded") from error
    if "\r" in contents or (contents and not contents.endswith("\n")):
        raise ValueError(f"{path}: use LF line endings and end the file with a newline")
    return contents


def split_frontmatter(
    skill_file: Path,
    contents: str,
) -> tuple[Mapping[str, object] | None, str | None, list[str]]:
    """Parse strict YAML frontmatter and retain the Markdown body."""
    lines = contents.splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n") != "---":
        return None, None, [f"{skill_file}: frontmatter must start with ---"]

    closing_line = next(
        (index for index, line in enumerate(lines[1:], 1) if line.rstrip("\r\n") == "---"),
        None,
    )
    if closing_line is None:
        return None, None, [f"{skill_file}: frontmatter closing --- is missing"]

    body = "".join(lines[closing_line + 1 :])
    try:
        parsed = yaml.load("".join(lines[1:closing_line]), Loader=StringKeyLoader)
    except yaml.YAMLError as error:
        return None, body, [f"{skill_file}: invalid YAML frontmatter: {error}"]
    if not isinstance(parsed, Mapping):
        return None, body, [f"{skill_file}: frontmatter must be a YAML mapping"]
    return parsed, body, []


def validate_frontmatter(
    skill_root: Path,
    skill_file: Path,
    frontmatter: Mapping[str, object],
) -> list[str]:
    """Validate the portable Agent Skills frontmatter subset."""
    if any(not isinstance(key, str) for key in frontmatter):
        return [f"{skill_file}: frontmatter keys must be strings"]
    errors: list[str] = []
    unexpected = sorted(set(frontmatter) - ALLOWED_FRONTMATTER_FIELDS)
    if unexpected:
        errors.append(f"{skill_file}: unsupported frontmatter fields: {', '.join(unexpected)}")

    name = frontmatter.get("name")
    if not isinstance(name, str):
        errors.append(f"{skill_file}: name must be a string")
    else:
        errors.extend(validate_name(skill_root, skill_file, name))

    description = frontmatter.get("description")
    if not isinstance(description, str) or not description.strip():
        errors.append(f"{skill_file}: description must be a non-empty string")
    elif len(description) > 1024:
        errors.append(f"{skill_file}: description must be at most 1024 characters")

    for field in ("license", "compatibility", "allowed-tools"):
        if field in frontmatter and (
            not isinstance(frontmatter[field], str) or not frontmatter[field].strip()
        ):
            errors.append(f"{skill_file}: {field} must be a non-empty string when provided")

    compatibility = frontmatter.get("compatibility")
    if isinstance(compatibility, str) and len(compatibility) > 500:
        errors.append(f"{skill_file}: compatibility must be at most 500 characters")

    metadata = frontmatter.get("metadata")
    errors.extend(validate_metadata(skill_file, metadata))
    strings = [value for value in frontmatter.values() if isinstance(value, str)]
    if isinstance(metadata, Mapping):
        strings.extend(value for value in metadata.values() if isinstance(value, str))
    if any(PLACEHOLDER.search(value) for value in strings):
        errors.append(f"{skill_file}: unresolved template placeholder in frontmatter")
    return errors


def get_skill_version(frontmatter: Mapping[str, object]) -> str:
    metadata = frontmatter.get("metadata")
    version = metadata.get("version") if isinstance(metadata, Mapping) else None
    return version if isinstance(version, str) and SEMVER_PATTERN.fullmatch(version) else ""


def validate_name(skill_root: Path, skill_file: Path, name: str) -> list[str]:
    errors: list[str] = []
    if not 1 <= len(name) <= 64:
        errors.append(f"{skill_file}: name must be between 1 and 64 characters")
    if not NAME_PATTERN.fullmatch(name):
        errors.append(f"{skill_file}: name must use lowercase letters, digits, and single hyphens")
    if name != skill_root.name:
        errors.append(f"{skill_file}: name must match directory {skill_root.name!r}")
    if name == "index":
        errors.append(f"{skill_file}: name 'index' is reserved for the catalog page")
    return errors


def validate_metadata(skill_file: Path, metadata: object) -> list[str]:
    if not isinstance(metadata, Mapping):
        return [f"{skill_file}: metadata must be a mapping"]
    if any(
        not isinstance(key, str) or not isinstance(value, str) for key, value in metadata.items()
    ):
        return [f"{skill_file}: metadata keys and values must be strings"]
    if "version" not in metadata:
        return [f"{skill_file}: metadata.version is required"]
    if not SEMVER_PATTERN.fullmatch(metadata["version"]):
        return [f"{skill_file}: metadata.version must be a valid SemVer 2.0 version"]
    return []


def resolve_relative_path(source: str, target: str) -> str:
    """Resolve a URL path within the skill without following filesystem links."""
    if target.startswith("/") or "\\" in target or re.match(r"[A-Za-z]:", target):
        raise ValueError("link must be relative")
    if not target:
        return source
    parts = list(PurePosixPath(source).parts[:-1])
    for part in PurePosixPath(target).parts:
        if part == "..":
            if not parts:
                raise ValueError("link escapes skill root")
            parts.pop()
        else:
            parts.append(part)
    return "/".join(parts)


def validate_links(
    paths: Mapping[str, Path],
    documents: Mapping[str, MarkdownDocument],
    source: str,
    document: MarkdownDocument,
) -> list[str]:
    errors: list[str] = []
    for target in document.links:
        try:
            url = urlsplit(target)
            if url.scheme in EXTERNAL_SCHEMES and source != "SKILL.md":
                continue
            if url.scheme or url.netloc:
                raise ValueError("link must be relative")
            linked = resolve_relative_path(source, unquote(url.path))
            if linked not in paths:
                raise ValueError("linked path does not exist or is not a regular file")
            if url.fragment and linked in documents:
                if unquote(url.fragment) not in documents[linked].anchors:
                    raise ValueError("linked Markdown anchor does not exist")
        except ValueError as error:
            errors.append(f"{paths[source]}: {error}: {target}")
    return errors


def validate_skill_changelogs(
    root: Path,
    documents: Mapping[str, MarkdownDocument],
    version: str,
) -> list[str]:
    missing = CHANGELOG_LANGUAGES.keys() - documents.keys()
    if missing:
        return [f"{root}: missing required {name}" for name in sorted(missing)]

    russian = root / "CHANGELOG.md"
    english = root / "CHANGELOG_EN.md"
    errors = validate_translation_hash(russian, english)
    versions: list[list[str]] = []
    category_sets: list[dict[str, set[str]]] = []
    for filename, language in CHANGELOG_LANGUAGES.items():
        path = root / filename
        document = documents[filename]
        allowed = SKILL_CHANGE_HEADINGS[language]
        headings = [title for level, title in document.headings if level == "h2"]
        versions.append(headings)
        categories_by_version = {
            heading: {
                allowed[title] for title in document.change_categories[heading] if title in allowed
            }
            for heading in headings
        }
        category_sets.append(categories_by_version)
        if (
            not headings
            or len(headings) != len(set(headings))
            or any(not SEMVER_PATTERN.fullmatch(heading) for heading in headings)
        ):
            errors.append(f"{path}: use unique SemVer level-two headings")
        elif version and headings[0] != version:
            errors.append(
                f"{path}: changelog needs entries for version {version}"
                " in its first version section"
            )
        elif any(
            semver_precedence(newer) < semver_precedence(older)
            for newer, older in pairwise(headings)
        ):
            errors.append(f"{path}: skill changelog versions must be in descending SemVer order")
        for heading, categories in document.change_categories.items():
            if not heading:
                errors.append(f"{path}: change categories must appear under a version heading")
            if len(categories) != len(set(categories)):
                errors.append(f"{path}: repeated change category in version {heading}")
            for title in dict.fromkeys(categories):
                if title not in allowed:
                    errors.append(f"{path}: unknown change category {title!r} for {language}")
                    continue
                records = document.change_records[heading, title]
                if not records or not all(has_visible_text("".join(parts)) for parts in records):
                    errors.append(
                        f"{path}: change category {title!r} in version {heading}"
                        " must have nonempty list entries"
                    )
        for heading, categories in categories_by_version.items():
            if not categories:
                errors.append(f"{path}: changelog needs entries for version {heading}")
        if any(not heading or not title for heading, title in document.change_records):
            errors.append(f"{path}: change entries must appear under a version and category")
    if versions[0] != versions[1]:
        errors.append(f"{root}: skill changelog versions differ between Russian and English")
    elif category_sets[0] != category_sets[1]:
        errors.append(f"{root}: skill changelog categories differ between Russian and English")
    return errors


def skill_history(path: Path) -> dict[str, dict[str, list[str]]]:
    """Collect published categories and visible list entries from one language edition."""
    document = skill_changelog_document(path, read_markdown(path))
    return {
        version: {
            category: [
                " ".join("".join(parts).split())
                for parts in document.change_records[version, category]
            ]
            for category in document.change_categories[version]
        }
        for level, version in document.headings
        if level == "h2"
    }


def validate_skill_history(previous: Path, current: Path, continuing: Iterable[str]) -> None:
    """Keep earlier bilingual entries for skills present in both releases."""
    for name in sorted(continuing):
        for filename in CHANGELOG_LANGUAGES:
            location = f"{name}/{filename}"
            earlier = skill_history(previous / location)
            later = skill_history(current / location)
            validate_history_order(earlier, later, location)
            for version, categories in earlier.items():
                if categories != later[version]:
                    raise ValueError(f"{location}: published version {version} was changed")


def validate_openai_metadata(metadata_file: Path, files: Mapping[str, Path]) -> list[str]:
    """Check the optional Codex UI metadata and its referenced icons."""
    try:
        parsed = yaml.load(metadata_file.read_text(encoding="utf-8"), Loader=StringKeyLoader)
    except (UnicodeDecodeError, yaml.YAMLError) as error:
        return [f"{metadata_file}: invalid YAML: {error}"]
    if not isinstance(parsed, Mapping):
        return [f"{metadata_file}: YAML root must be a mapping"]
    errors: list[str] = []
    for group in parsed:
        if group not in {"interface", "policy", "dependencies"}:
            errors.append(f"{metadata_file}: unsupported field {group!r}")
        elif not isinstance(parsed[group], Mapping):
            errors.append(f"{metadata_file}: {group} must be a mapping")
    interface = parsed.get("interface")
    if isinstance(interface, Mapping):
        errors.extend(validate_openai_interface(metadata_file, interface, files))
    policy = parsed.get("policy")
    if isinstance(policy, Mapping):
        for field, value in policy.items():
            if field != "allow_implicit_invocation" or not isinstance(value, bool):
                errors.append(f"{metadata_file}: policy requires boolean allow_implicit_invocation")
    dependencies = parsed.get("dependencies")
    if isinstance(dependencies, Mapping):
        errors.extend(validate_openai_dependencies(metadata_file, dependencies))
    return errors


def validate_openai_interface(
    path: Path,
    interface: Mapping[str, object],
    files: Mapping[str, Path],
) -> list[str]:
    fields = {
        "display_name",
        "short_description",
        "icon_small",
        "icon_large",
        "brand_color",
        "default_prompt",
    }
    errors: list[str] = []
    for key, value in interface.items():
        if key not in fields or not isinstance(value, str) or not value.strip():
            errors.append(f"{path}: unsupported interface field or empty string: {key}")
            continue
        if key in {"icon_small", "icon_large"}:
            try:
                if resolve_relative_path("SKILL.md", value) not in files:
                    raise ValueError("icon does not exist")
            except ValueError as error:
                errors.append(f"{path}: {key}: {error}: {value}")
        if key == "brand_color" and not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            errors.append(f"{path}: interface.brand_color must be a six-digit hex color")
        if key == "short_description" and not 25 <= len(value) <= 64:
            errors.append(f"{path}: interface.short_description must be 25–64 characters")
    return errors


def validate_openai_dependencies(path: Path, dependencies: Mapping[str, object]) -> list[str]:
    if not dependencies:
        return []
    tools = dependencies.get("tools")
    if set(dependencies) != {"tools"} or not isinstance(tools, list):
        return [f"{path}: dependencies must contain a tools list"]
    fields = {"type", "value", "description", "transport", "url"}
    errors: list[str] = []
    for index, tool in enumerate(tools):
        if (
            not isinstance(tool, Mapping)
            or tool.get("type") != "mcp"
            or "value" not in tool
            or any(
                key not in fields or not isinstance(value, str) or not value.strip()
                for key, value in tool.items()
            )
        ):
            errors.append(f"{path}: dependencies.tools[{index}] requires an MCP tool mapping")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a flat Agent Skills catalog.")
    parser.add_argument("catalog", nargs="?", default="src/skills", type=Path)
    args = parser.parse_args(argv)
    errors = validate_catalog(args.catalog)
    if errors:
        print("Skill validation failed:", file=sys.stderr)
        print(*[f"- {error}" for error in errors], sep="\n", file=sys.stderr)
        return 1
    print(f"Validated skill catalog: {args.catalog}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
