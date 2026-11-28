from pathlib import Path

import pytest

from tools import release
from tools.release import ReleaseError, extract_section, release_version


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


@pytest.mark.parametrize("heading", ["## 0.1.0", "## [0.1.0]", "## 0.1.0 - 2026-12-01", "## [0.1.0] - 2026-12-01"])
def test_the_section_ends_at_the_next_heading(heading: str) -> None:
    text = f"# Changelog\n\n{heading}\n\n### Added\n\n- one\n\n## 0.0.1\n\n- old\n"
    assert extract_section(text, "0.1.0") == "### Added\n\n- one"


@pytest.mark.parametrize("tail", ["", "\n[0.1.0]: https://example.invalid/v0.1.0\n"])
def test_the_last_section_ends_at_the_links_or_the_end(tail: str) -> None:
    assert extract_section(f"## 0.1.0\n\n- one\n{tail}", "0.1.0") == "- one"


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
    assert capsys.readouterr().out == "version=0.1.0.dev301\n"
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
