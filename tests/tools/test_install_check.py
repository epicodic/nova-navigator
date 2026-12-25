"""Tests of the pseudo-terminal runner used by the install check."""

import os
import sys
from pathlib import Path

import pytest

from tools import install_check
from tools.install_check import CheckError, run_until


def _run(code: str, tmp_path: Path, timeout: float = 10.0) -> None:
    run_until([sys.executable, "-c", code], b"MARKER", env=dict(os.environ), cwd=tmp_path, timeout=timeout)


def test_succeeds_when_the_marker_appears(tmp_path: Path) -> None:
    _run("import time; print('MARKER', flush=True); time.sleep(30)", tmp_path)


@pytest.mark.parametrize(
    "code",
    [
        "print('other')",
        "print('MARKER')",
        "import time; time.sleep(30)",
        "import time; print('MARKER\\nTraceback (most recent call last):', flush=True); time.sleep(30)",
    ],
    ids=["exits-without-marker", "exits-after-marker", "times-out", "prints-traceback"],
)
def test_fails(code: str, tmp_path: Path) -> None:
    with pytest.raises(CheckError):
        _run(code, tmp_path, timeout=3.0)


def test_missing_executable_raises_check_error_without_leaking_fds(tmp_path: Path) -> None:
    before = len(os.listdir("/proc/self/fd"))
    with pytest.raises(CheckError):
        run_until(["/nonexistent/nn-install-check"], b"MARKER", env=dict(os.environ), cwd=tmp_path, timeout=3.0)
    assert len(os.listdir("/proc/self/fd")) == before


def test_marker_split_by_sgr_sequences_succeeds(tmp_path: Path) -> None:
    _run("import time; print('MAR\\x1b[0mKER', flush=True); time.sleep(30)", tmp_path)


def test_coloured_traceback_fails(tmp_path: Path) -> None:
    code = "import time; print('MARKER\\n\\x1b[31mTrace\\x1b[0mback (most recent call last):\\x1b[0m', flush=True); time.sleep(30)"
    with pytest.raises(CheckError):
        _run(code, tmp_path, timeout=3.0)


def _record(monkeypatch: pytest.MonkeyPatch) -> tuple[list[tuple[list[str], dict[str, str] | None]], list[list[str]]]:
    commands: list[tuple[list[str], dict[str, str] | None]] = []
    started: list[list[str]] = []

    def fake_run(argv: list[str], *, env: dict[str, str] | None = None, **_kwargs: object) -> None:
        commands.append((argv, env))

    def fake_run_until(argv: list[str], _marker: bytes, **_kwargs: object) -> None:
        started.append(argv)

    monkeypatch.setattr(install_check, "_run", fake_run)
    monkeypatch.setattr(install_check, "run_until", fake_run_until)
    return commands, started


def test_tool_mode_installs_with_uv_tool_into_its_own_directories(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    commands, started = _record(monkeypatch)
    artifact = tmp_path / "x.whl"
    install_check._check_artifact(artifact, tmp_path, "1.0", tool=True)

    argv, env = commands[0]
    python = f"{sys.version_info.major}.{sys.version_info.minor}"
    assert argv == ["uv", "tool", "install", "--python", python, str(artifact)]
    assert env is not None
    assert env["UV_TOOL_DIR"] == str(tmp_path / "tools")
    assert env["UV_TOOL_BIN_DIR"] == str(tmp_path / "bin")
    probe, probe_env = commands[1]
    assert probe[0] == str(tmp_path / "tools" / "nova-navigator" / "bin" / "python")
    assert probe_env is not None
    assert probe_env["PATH"].startswith(f"{tmp_path / 'bin'}:")
    assert [call[0] for call in started] == [str(tmp_path / "bin" / "nn"), str(tmp_path / "bin" / "ned")]


def test_without_the_flag_a_virtual_environment_is_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    commands, started = _record(monkeypatch)
    install_check._check_artifact(tmp_path / "x.whl", tmp_path, "1.0", tool=False)
    assert [argv[:3] for argv, _ in commands[:2]] == [["uv", "venv", "--python"], ["uv", "pip", "install"]]
    assert started[0][0] == str(tmp_path / "venv" / "bin" / "nn")


@pytest.mark.parametrize(("flags", "tool"), [([], False), (["--tool"], True)])
def test_main_passes_the_flag_on(flags: list[str], tool: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[bool] = []

    def fake_check(_artifact: Path, _work: Path, _version: str, *, tool: bool) -> None:
        seen.append(tool)

    monkeypatch.setattr(install_check, "_check_artifact", fake_check)
    (tmp_path / "a.whl").touch()
    (tmp_path / "a.tar.gz").touch()
    monkeypatch.setattr(sys, "argv", ["install_check", "--dist", str(tmp_path), *flags])
    install_check.main()
    assert seen == [tool, tool]
