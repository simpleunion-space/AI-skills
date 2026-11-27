# SimpleUnion repository template catalog

This reference describes generation from GitHub tag `v1.0.6`. Every platform
uses Git and Python 3.12. The generation step produces files without running
Docker, .NET, Unity, or the generated project.

## Profile selection

| Profile | Parent | Composition group | Named component | Output |
| --- | --- | --- | --- | --- |
| `base` | — | — | No | Neutral repository foundation. |
| `net` | `base` | `net-components` | No | .NET 10 foundation with SDK settings and a solution. |
| `net-library` | `net` | `net-components` | Yes | Reusable .NET library (`<Name>.Core`) and paired xUnit tests. |
| `net-cliapp` | `net` | `net-components` | Yes | .NET CLI application with a launch smoke test. |
| `net-apiapp` | `net` | `net-components` | Yes | ASP.NET Core HTTP API and integration tests. |
| `net-webapp` | `net` | `net-components` | Yes | ASP.NET Core Razor Pages application. |
| `net-workerapp` | `net` | `net-components` | Yes | Long-running .NET Worker without API or UI. |
| `net-desktopapp` | `net` | `net-components` | Yes | Avalonia desktop application. |
| `net-unity` | `net` | `net-components` | Yes | Unity client with a Unity Editor project. |
| `python` | `base` | `python-components` | No | Python foundation with pytest and Ruff. |
| `python-library` | `python` | `python-components` | Yes | Reusable Python library. |
| `python-cliapp` | `python` | `python-components` | Yes | Python Typer CLI. |
| `python-apiapp` | `python` | `python-components` | Yes | HTTP API with Django REST Framework. |
| `python-webapp` | `python` | `python-components` | Yes | Django HTML application. |
| `python-workerapp` | `python` | `python-components` | Yes | Long-running Python Worker without a queue. |
| `mkdocs-site` | `base` | — | No | MkDocs Material documentation site. |
| `roadmap` | `base` | — | No | Roadmap files and local link validation. |
| `iac-base` | `base` | — | No | Tool-neutral infrastructure as code foundation. |
| `ansible` | `iac-base` | — | No | Ansible overlay on the IaC foundation. |
| `salt` | `iac-base` | — | No | Salt overlay on the IaC foundation. |

Supply one primary profile. For a combination, use distinct profiles in the
same .NET or Python composition group. The generator applies the inherited
foundation once and checks for path conflicts. Select `base`, `iac-base`,
`ansible`, `salt`, `mkdocs-site`, and `roadmap` individually. Select
`net-library` explicitly when the applications need its Core library.
`net-unity` does not automatically reference that library.

Keep a custom API or Worker name in profile mode if the recipe selects one
instance of that component. Use named components for repeated profiles,
custom names for other component types, or an explicit named list. Eligible named
profiles are marked in the table and must belong to one branch. Repeat a profile
with different names if needed. Named projects inherit the `net` or `python`
foundation. When the recipe includes multiple libraries, the generator wires
.NET or Python apps to the first library in the component order for that
branch. The other libraries are generated as separate components. Unity clients
are independent of these .NET library references.

## Generator arguments

From the checkout root, use a Python 3.12 interpreter. This example uses a
`python` command that already resolves to 3.12:

```text
python tools/generators/generate_repository.py --catalog-version 1.0.6 --name Portal --destination "/work/Portal" --profile base
```

Pass the interpreter, script, flags, and values as process arguments. On Windows,
`py -3.12` is suitable when the Python launcher is installed. On Linux and
macOS, use `python3.12` or another verified Python 3.12 interpreter.

| Mode | Additional arguments |
| --- | --- |
| Single profile | `--profile <profile>` |
| Combined profiles | `--profile <primary>` and one `--with-profile <profile>` per additional profile |
| Named components | One `--component <profile>=<name>` per component. Omit `--profile`, `--with-profile`, `--apiapp-name`, and `--workerapp-name`. |

For example, combine a .NET API and Web app with
`--profile net-apiapp --with-profile net-webapp`. In named mode, two APIs
use `--component net-apiapp=PublicApi --component net-apiapp=InternalApi`.

In profile mode, `--apiapp-name <name>` and `--workerapp-name <name>` apply
only when `net-apiapp` or `net-workerapp` is selected, respectively. Their
defaults are `<Name>.Api` and `<Name>.WorkerApp`. Check that the generated
component paths are distinct even ignoring case, including default names
of other selected profiles such as `<Name>.Core`, `<Name>.CliApp`, `<Name>.WebApp`, and
`<Name>.DesktopApp`. Unity uses the project name itself in profile mode.

| Version argument | Applies to | Allowed values and default |
| --- | --- | --- |
| `--dotnet-sdk-version` | .NET branch | `10.0.100` through `10.0.999`. Default `10.0.302`. |
| `--target-framework` | .NET branch | `net10.0`. |
| `--python-version` | Python branch and `mkdocs-site` | `3.minor` or `3.minor.patch`. Default `3.12`. |
| `--unity-version` | `net-unity` | Unity Editor version using letters, digits, or `_.+-`. Default `6000.3.28f1`. |

Omit optional arguments the user did not request. Reject irrelevant arguments
or ask the user to confirm a corrected recipe. Python profile versions describe
the generated project. The generator itself runs on Python 3.12. It validates
version syntax and supported .NET ranges. It does not check image availability.
A generated project that selects a non-default Unity version requires
`UNITY_EDITOR_IMAGE` at build time.

## Names and output

- In profile mode the project and any API or Worker override each start with
  an ASCII letter and match `^[A-Za-z][A-Za-z0-9._-]*$`. Reject Windows
  device stems in generated paths on every platform, including when followed by
  extensions (for example `NUL.Tool`). This includes `CON`, `PRN`, `AUX`,
  `NUL`, `COM1`–`COM9` and `LPT1`–`LPT9`. For .NET profile
  mode, the project name and any API or Worker name must also use dot-separated
  C# identifiers matching `[A-Za-z_][A-Za-z0-9_]*` without the
  [reserved segments](dotnet-names.md#c-namespace-segments).
  Accept `Company._Api`. Reject `_Api` and `Team.class`.
- In named mode, project and component names match `^[A-Za-z][A-Za-z0-9_]*$`
  and cannot be reserved filesystem names such as `CON`, `NUL` or `COM1`.
  Component names must be distinct ignoring case and after collapsing repeated
  underscores. Apply the C# identifier rules to the .NET project name and the
  first API and Worker names in their respective groups. Check every named .NET
  component against the [reserved component names](dotnet-names.md#named-net-components)
  ignoring case. For example, reject `net-cliapp=Lib` and accept
  `net-cliapp=Importer`.
  When Unity is selected,
  other component names must differ from the project name ignoring case.
  Named mode requires a filesystem that supports directory rename without
  replacement.
- Use the confirmed canonical absolute path under an existing, stable parent.
  Before resolving it, inspect the target and its existing ancestors for links
  and reparse points. Record their identities and recheck them before writing.
  Stop on access errors or changes. After generation, recheck the parent's
  identity before inspecting output. An error in writing files can leave a
  partial directory, especially in profile mode.
- A successful result includes root `templates.json` with the selected
  recipe and applied template versions. Check `generation.name`,
  `generation.mode`, and the ordered `generation.profiles` or
  `generation.components` against the request. Compare explicit overrides
  with `generation.apiappName`, `generation.workerappName`, and
  `generation.versions` as applicable. `templates.json` lists inherited
  profiles too.
- Expect a root `<Name>.code-workspace` everywhere and a root
  `<Name>.slnx` for .NET. Project and test components live under `src/` and
  `tests/`. The base verification entry is `tools/scripts/verify_template.py`.
  Catalog hosting and release workflows are not part of generated projects.

## Git environment

Construct a separate environment for each child process. Copy the ambient
environment except keys beginning with `GIT_` (case-insensitive). This clears
location variables such as `GIT_DIR`, `GIT_COMMON_DIR`, `GIT_WORK_TREE`,
`GIT_INDEX_FILE` and Git config injection variables such as `GIT_CONFIG_COUNT`.
Set `GIT_CONFIG_NOSYSTEM=1`, set `GIT_CONFIG_GLOBAL` to the OS null device
(`os.devnull` in Python), and set `GIT_TERMINAL_PROMPT=0`. Use the same
isolated environment for the official generator invocation.
Keep TLS verification enabled. Leave the parent process and its Git
configuration untouched.
