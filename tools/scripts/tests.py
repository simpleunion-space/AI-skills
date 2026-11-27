"""Run repository validators, tests, site builds and linters inside Compose."""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def main() -> int:
    python = sys.executable
    try:
        for module, arguments in (
            ("tools.validate_skills", ("src/skills",)),
            ("tools.check_translations", ()),
            ("tools.changelog", ()),
            ("pytest", ("-p", "no:cacheprovider")),
        ):
            subprocess.run([python, "-m", module, *arguments], check=True)
        with TemporaryDirectory(prefix="ai-skills-test-sites-") as directory:
            for platform in ("github", "gitverse"):
                subprocess.run(
                    [
                        python,
                        "-m",
                        "tools.build_site",
                        "--platform",
                        platform,
                        "--output-dir",
                        str(Path(directory) / platform),
                    ],
                    check=True,
                )
        for action, flags in (("check", ()), ("format", ("--check",))):
            subprocess.run(["ruff", action, "--no-cache", *flags, "."], check=True)
        yaml_paths = sorted(
            str(path)
            for directory in (".github", ".gitverse", "tools", "src")
            for path in Path(directory).rglob("*")
            if path.suffix in {".yaml", ".yml"} and path.is_file()
        )
        subprocess.run(["yamllint", "-c", ".yamllint", *yaml_paths], check=True)
    except subprocess.CalledProcessError as exc:
        return exc.returncode if exc.returncode > 0 else 128 - exc.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
