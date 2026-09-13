<!-- source-sha256: 9b46bce63f188f32c6ad3f433feed02e84c4eddbb0036f7ff64af7306a884238 -->

# GitHub integration

GitHub is used only to publish the public catalog and its versions. Canonical
skill sources still live only in `src/skills`.

## Pages

The catalog is published at
[`https://simpleunion-space.github.io/AiSkills/`](https://simpleunion-space.github.io/AiSkills/).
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
problem and **Feature request** for a scoped proposal. Blank Issues are
disabled. The forms do not assign labels or assignees, add an Issue to a
Project, or start a workflow.

The area field accepts a path, skill, template, profile, generator, or
documentation page. Do not include secrets, personal data, private paths, or
private logs.

## Releases

A full SemVer `vX.Y.Z` tag, including prerelease and build metadata, is the
version of the whole catalog. Pushing that tag starts the Release workflow
automatically; there is no separate manual trigger. Before publishing, the
workflow separately runs Compose `verify`, `tests`, and the active `build`.
Local build artifacts remain in the runner and do not replace pinned Release
assets.

A GitHub Release contains a `skills/` catalog ZIP, a manifest, and
`SHA256SUMS`. The manifest lists the source commit, versions, and checksums for
every skill. The workflow creates or resumes a draft Release, uploads its
assets, and only then publishes it. A published Release is never overwritten;
use GitHub Actions **Re-run** to resume a draft for the same tag.

Each of the three assets receives a GitHub provenance attestation. After
downloading, verify it together with the workflow identity:

```powershell
gh attestation verify <asset-path> --repo simpleunion-space/AiSkills --signer-workflow simpleunion-space/AiSkills/.github/workflows/release.yaml
```
