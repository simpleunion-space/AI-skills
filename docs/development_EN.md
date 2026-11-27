<!-- source-sha256: b51290b88363afb5d93aa6daff0d4fc63507e2113b0998d4454cba3a5b54250d -->

# Development

Checks on Windows, Linux, and macOS require Docker Engine and Docker Compose.
The Dockerfile specifies the Python, Git, GitHub CLI, and PowerShell releases.
System packages come from a signed Debian snapshot.
Python dependency versions are pinned in `tools/docker/requirements.lock`.
Compose rebuilds the image using the Docker cache before starting a service,
so Dockerfile and lockfile changes take effect on the next run.

Use major action tags in workflows, for example `@v4`. The two native
GitVerse Pages actions use the platform's documented `@v1.0.0`. Docker images
may use a version tag or `latest`.

| Action | Command | Result |
| --- | --- | --- |
| Verify | `docker compose -f tools/docker/verify.yaml run --rm verify` | Base contract and project structure |
| Tests | `docker compose -f tools/docker/tests.yaml run --rm tests` | Validators, tests, linters, and strict builds for both sites |
| Build | `docker compose -f tools/docker/build.yaml run --rm build` | ZIP, manifest, and `SHA256SUMS` in `build/catalog`, plus the site in `build/site` |
| Workspace | `docker compose -f tools/docker/compose.yaml up -d workspace` | Interactive container with the working tree |

The public `verify` calls `verify_template.py` to check the regular paths in
`templates.json`, unresolved tokens, and whitespace in both Git diffs.
It reports a Git diff skip when the tree has no Git metadata. It then
checks the required ai-skills files and directories, including the SKILL and
skill changelog templates and the English changelog template's `source-sha256`.

`tests` validates skills, translations, and changelogs, and runs pytest,
strict MkDocs builds for GitHub and GitVerse, Ruff, and yamllint. English
translations record the SHA-256 of their Russian sources. For a line-ending
error, first save both files with LF. Update `source-sha256` after translating
changes.

`build` copies the inputs into one temporary snapshot and uses it to produce
`build/catalog` and `build/site`. Both outputs are staged on the same volume.
One lock covers recovery, snapshotting, and replacement. The builder
journals the replacement, saves the previous
directories, and installs the new ones. A replacement failure restores the
previous outputs. If the process stops during replacement, the next `build`
restores them before building again and removes its own abandoned staging
directories. If recovery fails, the diagnostic points
to the journal. Keep the journal and its staging directory for manual recovery.

On Linux and macOS, `make -f make/Makefile` requires GNU Make and Python 3 on
the host. The `verify`, `build`, `tests`, `up`, and `down` targets use the
same Compose files. The first three Make commands write a
report under `reports/<action>/`. To stop the workspace without Make, run
`docker compose -f tools/docker/compose.yaml down`.

## Updating the base template

Initial adoption uses the `base` reference generated from the
`repo-templates` Git tag `v1.0.6`. The `release` source, generation
parameters, and required paths are recorded in `templates.json`. The updater
manages `make/common.mk` and `tools/scripts/run_compose.py`, and updates the
template record in `templates.json` when applying.

Run the following commands from a separate `repo-template` checkout with
trusted local tags. `PROJECT` is the absolute path to ai-skills. The value
`1.0.6` plans a check of the current base template. To upgrade, set
`template_version` to the chosen newer tag without the `v`.

```sh
template_version=1.0.6
make -f make/Makefile update-plan PROJECT="/path/to/ai-skills" TO="$template_version"
make -f make/Makefile update-apply PROJECT="/path/to/ai-skills" PLAN="/path/to/plan.json"
make -f make/Makefile update-recover PROJECT="/path/to/ai-skills"
```

Review the plan in `.tmp/template-update/` and report in
`reports/template-update/`. Reconcile the new release's required paths with
the project. Apply manually to a clean working tree after reviewing the plan.
If applying is interrupted, run `update-recover` before applying again. Review
the diff and run the Compose checks after recovery or updating.
[Updater documentation in Russian](https://github.com/simpleunion-space/repo-templates/blob/v1.0.6/docs/template-update.md)
