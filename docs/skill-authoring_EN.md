<!-- source-sha256: 4a8ebba467583999d9ebb8525c2b3a3c96acdfb28b9c0af8df8adfed7f3a2563 -->

# Authoring a skill

Create `src/skills/<skill-name>/`, where `<skill-name>` contains only lowercase
Latin letters, digits, and single hyphens. It must contain an English
`SKILL.md` with YAML frontmatter and Markdown instructions, a Russian
`CHANGELOG.md`, and an English `CHANGELOG_EN.md`. The site reserves the
name `index` for its index page.

Required frontmatter fields:

- `name`, exactly matching the directory name;
- `description`, stating the skill's purpose and when to invoke it.
- `metadata.version`, a skill-version string in the complete SemVer 2.0 format.

`metadata` is a required string mapping. Besides `version`, it can contain
optional string metadata such as `author`. The standard optional top-level
fields are `license`, `compatibility`, and `allowed-tools`. Do not add
platform-specific extensions to the common frontmatter. Use `agents/openai.yaml`
inside a skill for Codex UI metadata. Each group is optional:

| Group | Fields |
| --- | --- |
| `interface` | Strings `display_name`, `short_description` (25–64 characters), `default_prompt`, `brand_color` (`#RRGGBB`), `icon_small`, and `icon_large`. Icon paths are relative to the skill root. |
| `policy` | Boolean `allow_implicit_invocation`. |
| `dependencies.tools` | A list of objects with required strings `type: mcp` and `value`, and optional strings `description`, `transport`, and `url`. |

See the [Codex documentation](https://developers.openai.com/codex/skills/) for the interface.

## Skill version

Use a complete SemVer 2.0 string: `MAJOR.MINOR.PATCH`, with prerelease and
build metadata when needed, for example `1.0.0-rc.1+build.42`. A `v` prefix,
whitespace, and leading zeroes in numeric identifiers are not allowed. A new
skill starts at `1.0.0`.

Update the version manually and independently of the catalog tag and package
version in `pyproject.toml`. Increase MAJOR for an incompatible contract
change, MINOR for a new compatible capability, and PATCH for a behavior fix.
Editorial changes that do not change skill behavior need no version increase.

Record changes under a version heading such as `## 1.0.0`. Use `Добавлено`,
`Изменено`, and `Удалено` in Russian and `Added`, `Changed`, and `Removed`
in English. Give each version at least one category with a list of changes.
Both files must agree on version order and the categories for each version.
The first version matches `metadata.version`. Preserve the published sections
and entries. List versions in descending SemVer precedence. Changing only
build metadata keeps the same precedence. Use Markdown headings and list
items. Entries in comments and code examples do not count. After translating,
update `source-sha256` in the English file. Record skill version changes in
both root changelogs.

Keep the main file concise. Include visible instructions and replace every
`<<FILL_…>>` marker from the templates. Save Markdown as UTF-8 without a BOM,
with LF line endings and a final newline.

Put detailed reference material in `references/`, scripts in `scripts/`,
and static templates in `assets/`. Files in the ZIP have `0644` permissions.
Show the supported interpreter in the invocation, for example
`python scripts/example.py`. Local links resolve relative to the Markdown
file and must stay inside the skill. Validation checks rendered links and
anchors. Links shown as code examples remain text.

Use portable names and regular files and directories. Keep local `.env` and
`.env.*` files, keys, editor settings, caches, and installed dependencies
outside `src/skills`. Use `.env.example` with dummy values for sample configuration.
Run [Compose tests](development_EN.md) before submitting changes.
