import hashlib
import http.client
import json
import tomllib
import urllib.error
from collections.abc import Sequence
from pathlib import Path

import pytest
import yaml

from tools import release
from tools.release import ReleaseError, extract_section, fetch, is_prerelease, release_version


def test_a_tag_run_releases_the_project_version() -> None:
    assert release_version("push", "v0.1.0", 7, 1, "0.1.0") == "0.1.0"


@pytest.mark.parametrize("ref_name", ["v0.1.1", "0.1.0", "v0.1.0rc1", "main"])
def test_a_tag_that_does_not_match_the_project_version_fails(ref_name: str) -> None:
    with pytest.raises(ReleaseError, match="does not match"):
        release_version("push", ref_name, 7, 1, "0.1.0")


def test_a_rehearsal_gets_a_distinct_pre_release_version() -> None:
    assert release_version("workflow_dispatch", "main", 3, 1, "0.1.0") == "0.1.0.dev301"
    assert release_version("workflow_dispatch", "v0.1.0", 3, 2, "0.1.0") == "0.1.0.dev302"


@pytest.mark.parametrize(("event", "attempt", "project"), [("workflow_dispatch", 1, "0.1.0rc1"), ("workflow_dispatch", 100, "0.1.0"), ("pull_request", 1, "0.1.0")])
def test_unsupported_runs_fail(event: str, attempt: int, project: str) -> None:
    with pytest.raises(ReleaseError):
        release_version(event, "main", 3, attempt, project)


@pytest.mark.parametrize(("version", "expected"), [("0.1.0", False), ("0.1.0a1", True), ("0.1.0b2", True), ("0.1.0rc1", True), ("0.1.0.dev301", True)])
def test_a_pre_release_is_recognised(version: str, expected: bool) -> None:
    assert is_prerelease(version) is expected


@pytest.mark.parametrize("heading", ["## 0.1.0", "## [0.1.0]", "## 0.1.0 - 2026-12-01", "## [0.1.0] - 2026-12-01"])
def test_the_section_ends_at_the_next_heading(heading: str) -> None:
    text = f"# Changelog\n\n{heading}\n\n### Added\n\n- one\n\n## 0.0.1\n\n- old\n"
    assert extract_section(text, "0.1.0") == "### Added\n\n- one"


@pytest.mark.parametrize("tail", ["", "\n[0.1.0]: https://example.invalid/v0.1.0\n"])
def test_the_last_section_ends_at_the_links_or_the_end(tail: str) -> None:
    assert extract_section(f"## 0.1.0\n\n- one\n{tail}", "0.1.0") == "- one"


def test_a_heading_inside_a_code_block_does_not_end_the_section() -> None:
    text = "## 0.1.0\n\n```md\n## 0.0.1\n```\n\n- after\n\n## 0.0.1\n\n- old\n"
    assert extract_section(text, "0.1.0") == "```md\n## 0.0.1\n```\n\n- after"


def test_a_link_definition_in_the_middle_does_not_cut_off_the_text_after_it() -> None:
    text = "## 0.1.0\n\n- one\n\n[ref]: https://example.invalid/x\n\n- two\n\n## 0.0.1\n\n- old\n"
    assert extract_section(text, "0.1.0") == "- one\n\n[ref]: https://example.invalid/x\n\n- two"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("## 0.1.1\n\n- x\n", "no section"),
        ("## 0.1.0.dev1\n\n- x\n", "no section"),
        ("## 0.1.0\n\n- x\n\n## [0.1.0]\n\n- y\n", "more than one"),
        ("## 0.1.0\n\n## 0.0.1\n\n- x\n", "empty"),
    ],
)
def test_a_bad_section_fails(text: str, message: str) -> None:
    with pytest.raises(ReleaseError, match=message):
        extract_section(text, "0.1.0")


def _project(root: Path, changelog: str | None) -> None:
    (root / "pyproject.toml").write_text('[project]\nversion = "0.1.0"\n', encoding="utf-8")
    if changelog is not None:
        (root / "CHANGELOG.md").write_text(changelog, encoding="utf-8")


_ARGS = ["preflight", "--event", "workflow_dispatch", "--ref-name", "main", "--run-number", "3", "--run-attempt", "1"]


def test_preflight_prints_the_version_and_writes_the_notes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    _project(tmp_path, "## 0.1.0\n\n- one\n")
    monkeypatch.setattr(release, "_ROOT", tmp_path)
    release.main([*_ARGS, "--notes", str(tmp_path / "notes.md")])
    assert capsys.readouterr().out == "version=0.1.0.dev301\nprerelease=true\n"
    assert (tmp_path / "notes.md").read_text(encoding="utf-8") == "- one\n"


@pytest.mark.parametrize("changelog", [None, "## 0.0.1\n\n- old\n"])
def test_preflight_fails_with_one_line(changelog: str | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    _project(tmp_path, changelog)
    monkeypatch.setattr(release, "_ROOT", tmp_path)
    with pytest.raises(SystemExit) as exit_info:
        release.main([*_ARGS, "--notes", str(tmp_path / "notes.md")])
    assert exit_info.value.code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.count("\n") == 1
    assert "CHANGELOG.md" in captured.err


_FILES = {"nova_navigator-1.0-py3-none-any.whl": b"wheel", "nova_navigator-1.0.tar.gz": b"sdist"}


def _built(root: Path) -> Path:
    built = root / "built"
    built.mkdir()
    for name, data in _FILES.items():
        (built / name).write_bytes(data)
    return built


class _Index:
    """A fake index: the JSON listing plus the file downloads."""

    def __init__(
        self,
        files: dict[str, bytes],
        *,
        failures: int = 0,
        served: bytes | None = None,
        listing_replies: Sequence[bytes | Exception] | None = None,
        listed_digests: dict[str, str] | None = None,
    ) -> None:
        self.files = files
        self.failures = failures
        self.served = served
        self.listing_replies = list(listing_replies or [])
        self.listed_digests = listed_digests or {}
        self.urls: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.urls.append(url)
        if url.endswith("/json"):
            if self.listing_replies:
                reply = self.listing_replies.pop(0)
                if isinstance(reply, Exception):
                    raise reply
                return reply
            if self.failures:
                self.failures -= 1
                raise urllib.error.URLError("not there yet")
            entries = [{"filename": n, "url": f"https://files.invalid/{n}", "digests": {"sha256": self.listed_digests.get(n, hashlib.sha256(d).hexdigest())}} for n, d in self.files.items()]
            return json.dumps({"urls": entries}).encode()
        return self.served if self.served is not None else self.files[url.rsplit("/", 1)[1]]


class _Clock:
    """A clock that moves only when its sleep is called."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _fetch(root: Path, index: _Index, sleeps: list[float]) -> Path:
    out = root / "fetched"
    fetch("1.0", _built(root), out, opener=index, sleep=sleeps.append, attempts=3, delay=5.0)
    return out


def test_fetch_retries_until_the_index_answers(tmp_path: Path) -> None:
    index = _Index(_FILES, failures=2)
    sleeps: list[float] = []
    out = _fetch(tmp_path, index, sleeps)
    assert {p.name: p.read_bytes() for p in out.iterdir()} == _FILES
    assert sleeps == [5.0, 5.0]
    assert index.urls[0] == "https://test.pypi.org/pypi/nova-navigator/1.0/json"


def test_fetch_retries_an_http_error_from_the_listing(tmp_path: Path) -> None:
    index = _Index(_FILES, listing_replies=[http.client.IncompleteRead(b"{")])
    sleeps: list[float] = []
    out = _fetch(tmp_path, index, sleeps)
    assert {p.name: p.read_bytes() for p in out.iterdir()} == _FILES
    assert sleeps == [5.0]


def test_fetch_retries_a_truncated_listing(tmp_path: Path) -> None:
    index = _Index(_FILES, listing_replies=[b'{"urls": [{"filename": "nova_nav'])
    sleeps: list[float] = []
    out = _fetch(tmp_path, index, sleeps)
    assert {p.name: p.read_bytes() for p in out.iterdir()} == _FILES
    assert sleeps == [5.0]


def test_a_listing_of_unexpected_shape_fails_on_one_line(tmp_path: Path) -> None:
    index = _Index(_FILES, listing_replies=[b'{"files": []}'])
    sleeps: list[float] = []
    with pytest.raises(ReleaseError) as info:
        _fetch(tmp_path, index, sleeps)
    message = str(info.value)
    assert "not as expected" in message
    assert "\n" not in message
    assert sleeps == []
    assert len(index.urls) == 1


@pytest.mark.parametrize(
    ("index", "message", "waits"),
    [
        (_Index(_FILES, failures=9), "after 3 attempts", 2),
        (_Index(_FILES, listing_replies=[http.client.BadStatusLine("x")] * 9), "after 3 attempts", 2),
        (_Index({"nova_navigator-1.0.tar.gz": b"sdist"}), "after 3 attempts", 2),
        (_Index({**_FILES, "other.whl": b"x"}), "unexpected", 0),
        (_Index(_FILES, listed_digests={"nova_navigator-1.0.tar.gz": "0" * 64}), "listed for nova_navigator-1.0.tar.gz differs", 0),
        (_Index(_FILES, served=b"tampered"), "of the downloaded", 0),
    ],
    ids=["unreachable", "http-error", "missing-file", "extra-file", "listed-hash", "downloaded-hash"],
)
def test_fetch_fails(index: _Index, message: str, waits: int, tmp_path: Path) -> None:
    sleeps: list[float] = []
    with pytest.raises(ReleaseError, match=message):
        _fetch(tmp_path, index, sleeps)
    assert len(sleeps) == waits
    assert not (tmp_path / "fetched").exists()


def test_fetch_gives_up_at_the_deadline_without_waiting(tmp_path: Path) -> None:
    clock = _Clock()
    index = _Index(_FILES, failures=100)
    with pytest.raises(ReleaseError, match="within 30 s"):
        fetch("1.0", _built(tmp_path), tmp_path / "fetched", opener=index, sleep=clock.sleep, clock=clock, attempts=100, delay=10.0, deadline=30.0)
    # The last attempt starts at the deadline; no further wait is started after it.
    assert clock.now == 30.0
    assert len(index.urls) == 4


def test_the_fetch_deadline_and_request_timeouts_fit_the_verify_job() -> None:
    root = Path(__file__).parent.parent.parent
    workflow = yaml.safe_load((root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8"))
    limit = workflow["jobs"]["verify-testpypi"]["timeout-minutes"] * 60
    # An attempt requests the listing and the two files, each with its own timeout.
    worst_case = release._FETCH_DEADLINE_SECONDS + 3 * release._REQUEST_TIMEOUT_SECONDS
    assert worst_case < limit


def test_fetch_needs_one_built_wheel_and_sdist(tmp_path: Path) -> None:
    with pytest.raises(ReleaseError, match="one wheel and one sdist"):
        fetch("1.0", tmp_path, tmp_path / "out", opener=_Index(_FILES), sleep=[].append, attempts=1, delay=0.0)


def test_the_default_opener_refuses_other_schemes() -> None:
    with pytest.raises(ReleaseError, match="non-https"):
        release._open("file:///etc/hostname")


def test_the_real_changelog_has_a_section_for_the_project_version() -> None:
    root = Path(__file__).parent.parent.parent
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert extract_section((root / "CHANGELOG.md").read_text(encoding="utf-8"), version)
