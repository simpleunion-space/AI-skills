<!-- source-sha256: 3ae462556c59a2d5a6bc4566f7ec21ae7f09fa51ba2665175bf2990669c37b19 -->

# Skill template

Copy `SKILL.md.tmpl` to a new `src/skills/<skill-name>/SKILL.md` directory and
replace every `<<FILL_…>>` marker. Keep the required `metadata.version` and
change its value when appropriate. Remove only optional frontmatter fields that
do not apply: `license`, `compatibility`, `metadata.author`, and
`allowed-tools`. The directory name and `name` must match.

Copy `CHANGELOG.md.tmpl` and `CHANGELOG_EN.md.tmpl` to the same directory
and remove the `.tmpl` suffixes. Replace the markers with the first
capability under the exact `metadata.version`. Update `source-sha256` in
the English changelog from the Russian file.

`SKILL.ru.md.tmpl` is a reference translation. Do not copy it as the runnable
`SKILL.md`. See the full [authoring documentation](../../../docs/skill-authoring_EN.md).
