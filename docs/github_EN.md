<!-- source-sha256: 42f4853f4e73b2b95e750e33c7219025b4995f11b680cbe5989a2d349d48642a -->

# GitHub integration

GitHub publishes the catalog and its versions and accepts issues and pull
requests. See [hosting setup](hosting_EN.md) for GitVerse and GitFlic.

## Pages

The catalog is published at
[`https://simpleunion-space.github.io/ai-skills/`](https://simpleunion-space.github.io/ai-skills/).
The site has English and Russian versions. It is generated from `src/skills`
and the documentation into a temporary directory; generated pages are not
skill source files.

Publishing runs on changes to `master` and manually through GitHub Actions.
The workflow builds and publishes the site; the complete Compose check suite is
for Releases and local development.

Regular workflow YAML files use the `.yaml` extension. Issue Form files retain
the `.yml` extension required by GitHub.

## Issues

Only two bilingual forms are available: **Bug report** for a reproducible
problem and **Feature request** for a scoped proposal. Ordinary contributors
see only the configured forms. Maintainers can use **Maintainers only**.
The forms do not assign labels or assignees, add an Issue to a
Project, or start a workflow.

The area field accepts a path, skill, template, profile, generator, or
documentation page. Do not include secrets, personal data, private paths, or
private logs.

## Releases

The `vX.Y.Z` tag is the catalog version. The Python package and each skill
have separate versions. The owner prepares a release in this order.

1. Record changes under the exact SemVer version in both root changelogs.
   In `Added`, list the skill name and new version.
   In `Changed`, list its name and the old and new versions separated by
   `→`. In `Removed`, list the name and last version. Backtick-quote each
   name and version. Describe catalog and tool changes under `Repository`.
   Skill entries must match in both languages.
2. Update `CHANGELOG.md` and `CHANGELOG_EN.md` for every added or changed
   skill. The first version section in both files matches `metadata.version`.
   Record removed skills in the catalog changelogs.
3. Run the [Compose checks](development_EN.md), commit the changes, and
   create and push the tag. The first release uses `v1.0.0` and
   `## 1.0.0` in the changelogs.

```markdown
## 1.0.0

### Added

- `create-repository` `1.0.0`

### Repository

- Describe the catalog changes.
```

Pushing the tag starts verification of `refs/tags/vX.Y.Z`, followed by
Compose `verify`, `tests`, and `build`. The build reads the original files
from the event tag's tree. The baseline uses the fewest parent edges in
the Git history. At the same distance, more recent publication takes
precedence, followed by lexicographically greater tag names.
The workflow matches the previous manifest's SHA-256 to GitHub's asset
metadata and verifies the attestation against the exact workflow and tag.
A missing published tag or a failed attestation check stops the release.
The first release starts with an empty skill list. Previous version sections
are preserved in the catalog changelog and in the changelogs of continuing
skills.
GitHub Release notes come from the tagged version
section of both root changelogs. GitHub Releases tracks publication status.

Release runs proceed one at a time. Before attestation, the workflow
matches the ZIP inventory, frontmatter, and each skill's checksum to the
manifest. It then checks the previous release again, creates or resumes a
draft, verifies uploaded asset names and SHA-256 digests, and checks the
tag before publishing. A prerelease suffix marks the GitHub Release as a
prerelease. Latest is assigned to the stable release with the highest
SemVer precedence. Equal precedence preserves the existing release's
status. For a transient failure use **Re-run all jobs** within 30 days
of the original run. A rerun uses the original tagged code. If a fix needs
a code change, prepare a new SemVer tag. The workflow modifies assets only
in its draft. The [Immutable releases](https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases)
setting controls manual edits to published assets.

## Checksums and attestations

A Release has three assets: `ai-skills-vX.Y.Z.zip`,
`ai-skills-vX.Y.Z-manifest.json`, and `SHA256SUMS`. A `+` from build metadata
becomes `_` in filenames. The manifest records the catalog version, the
original tag, and skill versions. A local snapshot uses a content digest.
Release packaging and checks enforce a 16 MiB manifest limit. Both ZIP formats
sort paths and store 0644 permissions. Content SHA-256 uses sorted UTF-8
paths. Each file contributes its path length in eight big-endian bytes,
its path bytes, and the 32-byte SHA-256 of its content. Paths are relative
to the skill root for a skill and to `src/skills` for the catalog.

Download all three assets into an empty directory. Check the ZIP and manifest
as shown in the [installation guide](installation_EN.md). Use an authenticated
[GitHub CLI 2.106.0](https://github.com/cli/cli/releases/tag/v2.106.0) or later
to verify provenance. Set the selected release tag. The example verifies
`v1.0.0`.

```sh
tag=v1.0.0
repo=simpleunion-space/ai-skills
prefix="ai-skills-$(printf '%s' "$tag" | tr '+' '_')"
for asset in "$prefix.zip" "$prefix-manifest.json" SHA256SUMS; do
    gh attestation verify "$asset" --repo "$repo" \
        --signer-workflow "$repo/.github/workflows/release.yaml" --source-ref "refs/tags/$tag" || exit 1
done
```
