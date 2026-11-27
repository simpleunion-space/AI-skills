<!-- source-sha256: 68475cc3aedd004484415fddf028f6ef0b6e14b4427d945c4b76f55375745bb9 -->

# Installing a skill

Enter an existing project path and the skill name. Use `.agents/skills` for
Codex or `.claude/skills` for Claude Code. Windows requires PowerShell 7.
Linux and macOS require a POSIX shell and Python 3.12 or later.

- **From a checkout.** Run the example from the ai-skills root with an empty tag.
- **From a release.** Enter a tag from [GitHub Releases](https://github.com/simpleunion-space/ai-skills/releases).
  This mode requires an authenticated [GitHub CLI 2.106.0](https://github.com/cli/cli/releases/tag/v2.106.0)
  or later. The commands check both checksums, all three attestations, and the
  manifest version before writing. [Verifying attestations](github_EN.md)

Use an ordinary path to a project you can keep stable during installation.
The installer rejects links in the destination path and refuses to overwrite an
existing skill. If copying stops partway through, inspect the new directory
before retrying.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $skill = 'create-repository'
    $target = 'C:\work\my-project'
    $agent = '.agents/skills'
    $tag = ''
    $repo = 'simpleunion-space/ai-skills'

    if ($skill -cnotmatch '^[a-z0-9]+(?:-[a-z0-9]+)*$' -or
        $agent -cnotin @('.agents/skills', '.claude/skills')) {
        throw 'Invalid skill name or agent directory.'
    }
    if ($target -match '^[A-Za-z]:(?![/\\])' -or ($target -split '[/\\]') -contains '..') {
        throw 'Use an unambiguous project path without parent traversal.'
    }
    $target = [IO.Path]::GetFullPath($target, (Get-Location).ProviderPath)

    function Assert-Directory($path) {
        $item = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
        if (-not $item -or -not $item.PSIsContainer -or
            ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Expected an existing project directory without links: $path"
        }
    }

    function Assert-Project {
        for ($entry = [IO.DirectoryInfo]::new($target); $null -ne $entry; $entry = $entry.Parent) {
            Assert-Directory $entry.FullName
        }
    }

    function New-ChildDirectory($parent, $name) {
        Push-Location -LiteralPath $parent
        try {
            New-Item -ItemType Directory -Name $name | Out-Null
        } finally {
            Pop-Location
        }
    }

    function Install-VerifiedSkill($source) {
        if (-not (Test-Path -LiteralPath (Join-Path $source 'SKILL.md') -PathType Leaf)) {
            throw 'The requested skill was not found.'
        }
        Assert-Project
        $parent = $target
        foreach ($part in $agent.Split('/')) {
            $directory = Join-Path $parent $part
            if (-not (Get-Item -LiteralPath $directory -Force -ErrorAction SilentlyContinue)) {
                New-ChildDirectory $parent $part
            }
            Assert-Directory $directory
            $parent = $directory
        }
        $destination = Join-Path $parent $skill
        try {
            New-ChildDirectory $parent $skill
        } catch {
            if (Get-Item -LiteralPath $destination -Force -ErrorAction SilentlyContinue) {
                throw 'The target skill already exists.'
            }
            throw
        }
        Assert-Directory $destination
        Get-ChildItem -LiteralPath $source -Force | ForEach-Object {
            Copy-Item -LiteralPath $_.FullName -Destination $destination -Recurse
        }
    }

    Assert-Project
    if (-not $tag) {
        Install-VerifiedSkill (Join-Path 'src/skills' $skill)
        return
    }

    $ghVersion = @(gh --version)
    if ($LASTEXITCODE -ne 0 -or $ghVersion[0] -notmatch '^gh version (\d+\.\d+\.\d+)(?:\s|$)') {
        throw 'Unable to determine the GitHub CLI version.'
    }
    if ([version]$Matches[1] -lt [version]'2.106.0') {
        throw 'GitHub CLI 2.106.0 or later is required.'
    }
    $prefix = 'ai-skills-' + $tag.Replace('+', '_')
    $archive = "$prefix.zip"
    $manifest = "$prefix-manifest.json"
    $temporaryRoot = (Get-Item -LiteralPath ([IO.Path]::GetTempPath())).FullName
    $download = Join-Path $temporaryRoot ('ai-skills-' + [guid]::NewGuid().ToString())
    New-Item -ItemType Directory -Path $download | Out-Null

    try {
        gh release download $tag --repo $repo --dir $download --pattern $archive --pattern $manifest --pattern SHA256SUMS
        if ($LASTEXITCODE -ne 0) { throw 'Release download failed.' }
        $checksums = @(Get-Content -LiteralPath (Join-Path $download 'SHA256SUMS'))
        $expected = @(foreach ($name in @($archive, $manifest)) {
            $hash = (Get-FileHash -LiteralPath (Join-Path $download $name) -Algorithm SHA256).Hash
            "$($hash.ToLowerInvariant())  $name"
        })
        if ($checksums.Count -ne 2 -or $checksums[0] -cne $expected[0] -or $checksums[1] -cne $expected[1]) {
            throw 'SHA256SUMS does not match the ZIP and manifest.'
        }
        foreach ($name in @($archive, $manifest, 'SHA256SUMS')) {
            gh attestation verify (Join-Path $download $name) --repo $repo --signer-workflow "$repo/.github/workflows/release.yaml" --source-ref "refs/tags/$tag"
            if ($LASTEXITCODE -ne 0) { throw "Attestation verification failed: $name" }
        }
        $catalog = Get-Content -LiteralPath (Join-Path $download $manifest) -Raw | ConvertFrom-Json
        if ($catalog.tag -cne $tag -or $catalog.catalog_version -cne $tag.Substring(1) -or $catalog.skills.name -cnotcontains $skill) {
            throw 'The manifest does not describe the selected tag and skill.'
        }
        $unpacked = Join-Path $download 'unpacked'
        Expand-Archive -LiteralPath (Join-Path $download $archive) -DestinationPath $unpacked
        Install-VerifiedSkill (Join-Path (Join-Path $unpacked 'skills') $skill)
    } finally {
        $temporary = Get-Item -LiteralPath $download -Force -ErrorAction SilentlyContinue
        $separator = [IO.Path]::DirectorySeparatorChar
        if ($temporary -and $temporary.PSIsContainer -and
            -not ($temporary.Attributes -band [IO.FileAttributes]::ReparsePoint) -and
            $temporary.Parent.FullName.TrimEnd($separator) -ceq $temporaryRoot.TrimEnd($separator)) {
            Remove-Item -LiteralPath $temporary.FullName -Recurse -Force
        }
    }
}
```

```sh
(
    set -eu
    skill=create-repository
    target=/path/to/my-project
    agent=.agents/skills
    tag=''
    repo=simpleunion-space/ai-skills

    install_skill() {
        python3 - "$target" "$agent" "$skill" "$@" <<'PY'
import re
import shutil
import stat
import sys
from pathlib import Path

target, agent, skill, *sources = sys.argv[1:]
if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", skill) or agent not in {
    ".agents/skills", ".claude/skills",
}:
    sys.exit("Invalid skill name or agent directory.")
project = Path(target).absolute()
if ".." in project.parts:
    sys.exit("Use an unambiguous project path without parent traversal.")

def check_directory(path):
    if not stat.S_ISDIR(path.lstat().st_mode):
        sys.exit(f"Expected an existing project directory without links: {path}")

try:
    for folder in (*reversed(project.parents), project):
        check_directory(folder)
except FileNotFoundError:
    sys.exit("The target project must exist.")

if sources:
    source = Path(sources[0])
    if not (source / "SKILL.md").is_file():
        sys.exit("The requested skill was not found.")
    parent = project
    for part in agent.split("/"):
        parent /= part
        try:
            parent.mkdir()
        except FileExistsError:
            pass
        check_directory(parent)
    destination = parent / skill
    try:
        destination.mkdir()
    except FileExistsError:
        sys.exit("The target skill already exists.")
    shutil.copytree(source, destination, dirs_exist_ok=True, symlinks=True)
PY
    }

    install_skill
    if [ -z "$tag" ]; then
        install_skill "src/skills/$skill"
        exit
    fi

    python3 -c 'import re, sys
match = re.match(r"gh version (\d+)\.(\d+)\.(\d+)(?:\s|$)", sys.argv[1])
if not match or tuple(map(int, match.groups())) < (2, 106, 0):
    sys.exit("GitHub CLI 2.106.0 or later is required.")
' "$(gh --version)"

    prefix="ai-skills-$(printf '%s' "$tag" | tr '+' '_')"
    archive="$prefix.zip"
    manifest="$prefix-manifest.json"
    download="$(mktemp -d)"
    download="$(cd -- "$download" && pwd -P)"
    trap 'rm -rf -- "$download"' 0
    gh release download "$tag" --repo "$repo" --dir "$download" \
        --pattern "$archive" --pattern "$manifest" --pattern SHA256SUMS

    python3 - "$download" "$archive" "$manifest" <<'PY'
import hashlib
import sys
from pathlib import Path

folder = Path(sys.argv[1])
expected = []
for name in sys.argv[2:]:
    with (folder / name).open("rb") as file:
        expected.append(f"{hashlib.file_digest(file, 'sha256').hexdigest()}  {name}\n")
if (folder / "SHA256SUMS").read_bytes() != "".join(expected).encode():
    sys.exit("SHA256SUMS does not match the ZIP and manifest.")
PY
    for name in "$archive" "$manifest" SHA256SUMS; do
        gh attestation verify "$download/$name" --repo "$repo" \
            --signer-workflow "$repo/.github/workflows/release.yaml" --source-ref "refs/tags/$tag"
    done
    python3 - "$download" "$archive" "$manifest" "$tag" "$skill" <<'PY'
import json
import sys
from pathlib import Path
from zipfile import ZipFile

download, archive, manifest, tag, skill = sys.argv[1:]
folder = Path(download)
catalog = json.loads((folder / manifest).read_text(encoding="utf-8"))
if (
    catalog["tag"] != tag
    or catalog["catalog_version"] != tag[1:]
    or not any(entry["name"] == skill for entry in catalog["skills"])
):
    sys.exit("The manifest does not describe the selected tag and skill.")
with ZipFile(folder / archive) as bundle:
    bundle.extractall(folder / "unpacked")
PY
    install_skill "$download/unpacked/skills/$skill"
)
```

Restart the agent if it does not see the installed skill. The skill version
is recorded in `metadata.version` and the release manifest.
