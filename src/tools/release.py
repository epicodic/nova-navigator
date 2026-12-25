"""Release steps of the publishing workflow: ``uv run release_tool preflight|fetch``."""

import argparse
import hashlib
import http.client
import json
import re
import sys
import time
import tomllib
import urllib.request
from collections.abc import Callable
from pathlib import Path

_ROOT = Path(__file__).parent.parent.parent
_PLAIN_VERSION = re.compile(r"\d+\.\d+\.\d+")
_PRERELEASE = re.compile(r"a|b|rc|dev")
# Run numbers are multiplied by this, so that every attempt of a run has its own version.
_ATTEMPTS_PER_RUN = 100
# A link reference definition such as "[0.1.0]: https://..." ends the last changelog section.
_LINK_REFERENCE = re.compile(r"\[[^\]]+\]:\s")
_FENCES = ("```", "~~~")
_INDEX = "https://test.pypi.org/pypi/nova-navigator"
_FETCH_ATTEMPTS = 30
_FETCH_DELAY_SECONDS = 10.0
# The fetch stops starting attempts after this long; the verify job has a time limit of 20 minutes.
_FETCH_DEADLINE_SECONDS = 600.0
_REQUEST_TIMEOUT_SECONDS = 60.0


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


def is_prerelease(version: str) -> bool:
    """Return whether *version* is an alpha, beta, release candidate or development release."""
    return _PRERELEASE.search(version) is not None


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
    # Blank lines and link definitions are held back until text follows them, so that a trailing block of links is dropped.
    held: list[str] = []
    fence: str | None = None
    for line in lines[starts[0] + 1 :]:
        stripped = line.strip()
        if fence is None and line.startswith("## "):
            break
        if fence is not None:
            if stripped.startswith(fence):
                fence = None
        elif stripped[:3] in _FENCES:
            fence = stripped[:3]
        elif not stripped or _LINK_REFERENCE.match(line):
            held.append(line)
            continue
        body.extend(held)
        held = []
        body.append(line)
    text = "\n".join(body).strip()
    if not text:
        raise ReleaseError(f"CHANGELOG.md section for {version} is empty")
    return text


class _NotYetListed(Exception):
    """The index does not list all files yet."""


_RETRYABLE = (OSError, http.client.HTTPException, json.JSONDecodeError, UnicodeDecodeError, _NotYetListed)


def _open(url: str) -> bytes:
    if not url.startswith("https://"):
        raise ReleaseError(f"refusing a non-https URL: {url}")
    with urllib.request.build_opener().open(url, timeout=_REQUEST_TIMEOUT_SECONDS) as response:
        data: bytes = response.read()
    return data


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _built_hashes(built: Path) -> dict[str, str]:
    wheels = list(built.glob("*.whl"))
    sdists = list(built.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        raise ReleaseError(f"expected one wheel and one sdist in {built}")
    return {path.name: _sha256(path.read_bytes()) for path in (*wheels, *sdists)}


def _listing(version: str, opener: Callable[[str], bytes]) -> dict[str, tuple[str, str]]:
    """Return the download URL and SHA-256 of every file the index lists for *version*."""
    data = opener(f"{_INDEX}/{version}/json")
    try:
        listing = json.loads(data)
        return {entry["filename"]: (entry["url"], entry["digests"]["sha256"]) for entry in listing["urls"]}
    except (KeyError, TypeError) as error:
        raise ReleaseError(f"the TestPyPI listing of {version} is not as expected") from error


def _download(version: str, expected: dict[str, str], opener: Callable[[str], bytes]) -> dict[str, bytes]:
    listed = _listing(version, opener)
    extra = sorted(set(listed) - set(expected))
    if extra:
        raise ReleaseError(f"TestPyPI lists unexpected files: {', '.join(extra)}")
    missing = sorted(set(expected) - set(listed))
    if missing:
        raise _NotYetListed(f"not listed: {', '.join(missing)}")
    files: dict[str, bytes] = {}
    for name, digest in expected.items():
        url, listed_digest = listed[name]
        if listed_digest != digest:
            raise ReleaseError(f"SHA-256 listed for {name} differs from the built file")
        data = opener(url)
        if _sha256(data) != digest:
            raise ReleaseError(f"SHA-256 of the downloaded {name} differs from the built file")
        files[name] = data
    return files


def _describe(error: BaseException | None) -> str:
    if error is None:
        return "no attempt was made"
    return str(error) or type(error).__name__


def fetch(
    version: str,
    built: Path,
    out: Path,
    *,
    opener: Callable[[str], bytes] = _open,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    attempts: int = _FETCH_ATTEMPTS,
    delay: float = _FETCH_DELAY_SECONDS,
    deadline: float = _FETCH_DEADLINE_SECONDS,
) -> None:
    """Download the files of *version* from TestPyPI into *out* and compare them with the files in *built*.

    No attempt starts later than *deadline* seconds after the first one.

    Raises:
        ReleaseError: If the files differ, or the index does not list them within *attempts* tries and *deadline* seconds.
    """
    expected = _built_hashes(built)
    started = clock()
    last: Exception | None = None
    tries = 0
    while tries < attempts:
        if tries:
            if clock() + delay - started > deadline:
                break
            sleep(delay)
        tries += 1
        try:
            files = _download(version, expected, opener)
        except _RETRYABLE as error:
            last = error
            continue
        out.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            (out / name).write_bytes(data)
        return
    reason = f"after {tries} attempts" if tries >= attempts else f"within {deadline:g} s"
    raise ReleaseError(f"TestPyPI did not serve {version} {reason}: {_describe(last)}") from last


def _fetch(args: argparse.Namespace) -> None:
    fetch(args.version, args.built, args.out)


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
    print(f"prerelease={str(is_prerelease(version)).lower()}")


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
    download = commands.add_parser("fetch", help="download the TestPyPI files and compare their hashes")
    download.add_argument("--version", required=True)
    download.add_argument("--built", type=Path, required=True, help="directory with the built files")
    download.add_argument("--out", type=Path, required=True, help="directory for the downloaded files")
    download.set_defaults(run=_fetch)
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
