"""Release steps of the publishing workflow: ``uv run release_tool preflight``."""

import argparse
import re
import sys
import tomllib
from pathlib import Path

_ROOT = Path(__file__).parent.parent.parent
_PLAIN_VERSION = re.compile(r"\d+\.\d+\.\d+")
# Run numbers are multiplied by this, so that every attempt of a run has its own version.
_ATTEMPTS_PER_RUN = 100
# A link reference definition such as "[0.1.0]: https://..." ends the last changelog section.
_LINK_REFERENCE = re.compile(r"\[[^\]]+\]:\s")


class ReleaseError(Exception):
    """The release cannot proceed."""


def release_version(event: str, ref_name: str, run_number: int, run_attempt: int, project: str) -> str:
    """Return the version to publish for a workflow run.

    Raises:
        ReleaseError: If the tag does not match, the event is unsupported or no rehearsal version can be formed.
    """
    if event == "push":
        if ref_name != f"v{project}":
            raise ReleaseError(f"tag {ref_name} does not match the project version {project} (expected v{project})")
        return project
    if event != "workflow_dispatch":
        raise ReleaseError(f"unsupported event: {event}")
    if not _PLAIN_VERSION.fullmatch(project):
        raise ReleaseError(f"a rehearsal needs a plain X.Y.Z project version, not {project}")
    if not 0 < run_attempt < _ATTEMPTS_PER_RUN:
        raise ReleaseError(f"run attempt {run_attempt} is outside 1..{_ATTEMPTS_PER_RUN - 1}")
    return f"{project}.dev{run_number * _ATTEMPTS_PER_RUN + run_attempt}"


def extract_section(changelog: str, version: str) -> str:
    """Return the body of the changelog section of *version*.

    Raises:
        ReleaseError: If the section is missing, duplicated or empty.
    """
    escaped = re.escape(version)
    heading = re.compile(rf"## (?:{escaped}|\[{escaped}\])(?: - .*)?")
    lines = changelog.splitlines()
    starts = [index for index, line in enumerate(lines) if heading.fullmatch(line.rstrip())]
    if not starts:
        raise ReleaseError(f"CHANGELOG.md has no section for {version}")
    if len(starts) > 1:
        raise ReleaseError(f"CHANGELOG.md has more than one section for {version}")
    body: list[str] = []
    for line in lines[starts[0] + 1 :]:
        if line.startswith("## ") or _LINK_REFERENCE.match(line):
            break
        body.append(line)
    text = "\n".join(body).strip()
    if not text:
        raise ReleaseError(f"CHANGELOG.md section for {version} is empty")
    return text


def _preflight(args: argparse.Namespace) -> None:
    project: str = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    version = release_version(args.event, args.ref_name, args.run_number, args.run_attempt, project)
    changelog = _ROOT / "CHANGELOG.md"
    if not changelog.is_file():
        raise ReleaseError("CHANGELOG.md is missing")
    # The section is looked up by the project version, also for rehearsals.
    notes: Path = args.notes
    notes.write_text(extract_section(changelog.read_text(encoding="utf-8"), project) + "\n", encoding="utf-8")
    print(f"version={version}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Release steps of the publishing workflow.")
    commands = parser.add_subparsers(required=True)
    preflight = commands.add_parser("preflight", help="compute the version and check tag and changelog")
    preflight.add_argument("--event", required=True)
    preflight.add_argument("--ref-name", required=True)
    preflight.add_argument("--run-number", type=int, required=True)
    preflight.add_argument("--run-attempt", type=int, required=True)
    preflight.add_argument("--notes", type=Path, required=True, help="file to write the release notes to")
    preflight.set_defaults(run=_preflight)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = _build_parser().parse_args(argv)
    try:
        args.run(args)
    except (ReleaseError, OSError, ValueError, KeyError) as error:
        sys.stderr.write(f"release check failed: {error}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
