<!-- source-sha256: 8400dc6cd9ac46e39e7c33bd322626c556ace55c7e540e0f5c8d55a589653856 -->

# Changelog

## 1.0.0

### Added

- Select and confirm any of the 20 SimpleUnion project profiles, compatible
  .NET or Python profile combinations, and named components.
- Generate on Windows, Linux, and macOS with the official Python 3.12
  generator from the GitHub catalog tag `v1.0.6`, even if a branch has the
  same name.
- Isolate child processes and verify the temporary Git repository paths
  before configuring the source. Validate component names against the selected
  release rules.
- Validate the generation arguments and destination before generation.
  Then check `templates.json`, the workspace, and the .NET solution
  without running project checks.
- Use the order of named libraries to select the one that applications
  reference. Document `UNITY_EDITOR_IMAGE` for builds targeting a custom Unity
  version.
