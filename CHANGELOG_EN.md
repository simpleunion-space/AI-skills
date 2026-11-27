<!-- source-sha256: 8564b0321b36a2ab55717fa8820897d3489b719ceb8606691d9a32fa1c7df250 -->
# ai-skills changelog

## 1.0.0

### Added

- `create-repository` `1.0.0`

### Repository

- Canonical skill catalog, Agent Skills validation, independent skill versions
  and per-skill changelogs.
- Local ZIP, manifest, checksums and bilingual site builds through Docker
  Compose. Adoption of the base template from `repo-templates` `v1.0.6`.
- A shared snapshot for the ZIP and site, recovery after interrupted output
  replacement, and cleanup of abandoned snapshots. The installer checks
  checksums, the tag, and attestations, then reserves the skill name before copying.
- Pages on GitHub and GitVerse. Tag-based GitHub Releases with versioned
  manifests, changelog verification, checksums and attestations.
