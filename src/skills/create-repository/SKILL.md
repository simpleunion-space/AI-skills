---
name: create-repository
description: Scaffold a new project from the SimpleUnion repo-templates catalog. Use for requests to create a repository from a SimpleUnion template, including single profiles, compatible .NET or Python profile combinations, and named components. Confirm the project and destination before invoking the generator.
compatibility: Requires Git, HTTPS access to GitHub, and Python 3.12 on Windows, Linux, or macOS.
metadata:
  version: "1.0.0"
---

# Create a SimpleUnion repository

Use this workflow for project generation. For an audit or a planning request,
read the relevant files and report findings without invoking the generator.

## Select and confirm

Use the [catalog reference](references/repo-template.md) to choose profiles and
validate the request. Map a .NET library to `net-library`, a CLI or console app
to `net-cliapp`, and a Unity project to `net-unity`. Use `net` for the
foundation alone. Clarify a generic .NET request before choosing for the user.

### Choose the generation mode

- In profile mode, select a primary profile and any compatible additional
  profiles. A custom name for the single .NET API or Worker in this mode
  uses `--apiapp-name` or `--workerapp-name` with its corresponding profile.
- Use named mode for repeated profiles, names for other component types,
  or a request for an explicit list of named components. Use `--component`
  for every entry. Ask for clarification if the user mixes the two modes
  or requests an override for a component or runtime that is absent.

Validate project and component names, composition, generated path conflicts,
and explicit overrides against the reference. Confirm the mode, ordered recipe,
project name, canonical absolute destination, and requested overrides before
initializing Git, fetching, or writing.

### Check the destination

Resolve relative paths against the working directory. Before resolving any
filesystem aliases, inspect the supplied path and its existing ancestors for
symlinks, junctions and other reparse points, including dangling links. Reject
ambiguous drive-relative paths on Windows. Use the canonical absolute path in
the confirmation and in all generator arguments.

Reject filesystem roots, the current repository root or its ancestors, home
directories, destination files and unreadable destinations. Count hidden
entries and stop on inspection errors. Profile mode allows an absent or empty
directory. Named mode requires an absent destination. Use an existing parent
directory that the user controls and can keep stable during generation.
Record the identity of the parent and its ancestors, and the destination's
absence or identity and emptiness, as part of the confirmed path checks.

## Use the GitHub release

Check Git and the Python 3.12 interpreter.

1. Create a unique temporary directory outside the destination. For every Git
   command and the generator, use the [isolated child environment](references/repo-template.md#git-environment).
   Run `git init --template= .` inside the new directory. Before editing
   the Git config or refs, use
   `git rev-parse --path-format=absolute --absolute-git-dir --git-common-dir --show-toplevel`.
   Require both Git directories to be the new directory's own ordinary
   `.git` and the worktree to be the new directory itself. Stop on any
   mismatch or linked metadata. Only then run
   `git remote add origin https://github.com/simpleunion-space/repo-templates.git`
   only inside that directory. Check that `git remote get-url origin` returns the
   literal HTTPS URL. Stop if Git configuration rewrites it.
2. From that directory, run the exact tag fetch and detached checkout:

   ```text
   git fetch --no-tags origin refs/tags/v1.0.6:refs/tags/v1.0.6
   git checkout --detach refs/tags/v1.0.6
   ```

   Require that both commands succeed, the trimmed contents of `VERSION` equal
   `1.0.6`, and
   `tools/generators/generate_repository.py` exists. If any check fails, stop
   before generation. Fetch the exact tag even if a branch has the same name.
3. Immediately before generation, recheck the canonical destination and the
   recorded identities. If the path, identities, or required empty or absent
   state has changed since confirmation, stop and confirm again before writing.
   Run the [official Python generator](references/repo-template.md#generator-arguments)
   from the temporary checkout root with `--catalog-version 1.0.6`. Pass each
   value as a separate process argument, and include only relevant overrides
   the user explicitly requested.

## Verify and report

Recheck the parent's identity and path and verify that the result is an ordinary
directory at the confirmed destination. If that path changed, stop and report
the uncertainty without following the new path. Inspect the result without
running project checks. Require a root `templates.json` with `source: release`,
the confirmed mode, project name,
ordered profile or component list and explicit overrides. Verify the selected
and inherited profiles appear exactly once, with version `1.0.6` and no
unexpected profile.
Check for root `<Name>.code-workspace`, root `<Name>.slnx` for .NET, and
absence of a root `.git` file, directory, or link.

On success, report the destination, selected profiles or named components,
requested overrides, and source URL and tag. Leave Git initialization, remotes,
commits, builds, and publication to the user.

Always remove only the temporary source directory. If fetching, source
validation, generation, or output verification fails, report the stage and
whether the destination could contain partial output. Preserve any destination
contents.
