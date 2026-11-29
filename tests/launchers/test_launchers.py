"""Tests for the nn and ned launcher wrappers in launchers/."""

import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
LAUNCHERS_SRC = REPO / "launchers"
BASE_ENV = {"PATH": "/usr/bin:/bin"}
ARGS = ("two words", "", "--flag=x", "-x")
# Variables the shell may set or update on its own; not part of the REQ-13 comparison.
SHELL_BOOKKEEPING = {"_", "PWD", "OLDPWD", "SHLVL"}

# Fake venv entry point. Records its argv, env and cwd next to itself as <name>.args/.env/.cwd.
FAKE_ENTRY_POINT = """#!/bin/sh
printf '%s\\0' "$@" > "$0.args"
/usr/bin/env > "$0.env"
pwd -P > "$0.cwd"
if [ -n "${FAKE_SIGNAL:-}" ]; then kill -"$FAKE_SIGNAL" $$; fi
exit ${FAKE_EXIT:-0}
"""


@pytest.fixture
def container(tmp_path: Path) -> Path:
    """Return a fake nova-navigator checkout with launchers/ and a fake .venv/bin/{nn,ned}."""
    root = tmp_path / "nova-navigator"
    shutil.copytree(LAUNCHERS_SRC, root / "launchers")
    bin_dir = root / ".venv" / "bin"
    bin_dir.mkdir(parents=True)
    for name in ("nn", "ned"):
        script = bin_dir / name
        script.write_text(FAKE_ENTRY_POINT)
        script.chmod(0o755)
    return root


def run(
    container: Path,
    name: str,
    *args: str,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run launchers/<name> with a minimal, explicit environment."""
    full_env = {**BASE_ENV, **(env or {})}
    return subprocess.run(
        [str(container / "launchers" / name), *args],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env=full_env,
        cwd=cwd or container.parent,
    )


def read_args(container: Path, name: str) -> list[str]:
    raw = (container / ".venv" / "bin" / f"{name}.args").read_bytes()
    return raw.decode().split("\0")[:-1]


def read_child_env(container: Path, name: str) -> dict[str, str]:
    lines = (container / ".venv" / "bin" / f"{name}.env").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line)


@pytest.mark.parametrize("name", ["nn", "ned"])
def test_args_passed_verbatim(container: Path, name: str) -> None:
    result = run(container, name, *ARGS)

    assert result.returncode == 0, result.stderr
    assert read_args(container, name) == list(ARGS)


@pytest.mark.parametrize("code", [0, 1, 42])
def test_exit_code_passed_through(container: Path, code: int) -> None:
    result = run(container, "nn", env={"FAKE_EXIT": str(code)})

    assert result.returncode == code


@pytest.mark.parametrize(
    ("signal_name", "expected"),
    [("INT", 130), ("TERM", 143), ("KILL", 137)],
)
def test_signal_death_returns_128_plus_n(container: Path, signal_name: str, expected: int) -> None:
    result = run(container, "nn", env={"FAKE_SIGNAL": signal_name})

    assert result.returncode == expected


def test_runs_via_symlink(container: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "nn").symlink_to(container / "launchers" / "nn")

    result = subprocess.run(
        ["nn", "via-link"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={"PATH": f"{bin_dir}:/usr/bin:/bin"},
        cwd=tmp_path,
    )

    assert result.returncode == 0, result.stderr
    assert read_args(container, "nn") == ["via-link"]


@pytest.mark.parametrize(
    "launch_env",
    [
        pytest.param({}, id="without_venv"),
        pytest.param({"VIRTUAL_ENV": "/other/venv", "PATH": "/other/venv/bin:/usr/bin:/bin"}, id="with_other_venv"),
    ],
)
def test_env_unchanged(container: Path, launch_env: dict[str, str]) -> None:
    result = run(container, "nn", env=launch_env)

    assert result.returncode == 0, result.stderr
    expected = {**BASE_ENV, **launch_env}
    child = read_child_env(container, "nn")
    for key in ("VIRTUAL_ENV", "PATH"):
        assert (key in child) == (key in expected)
        if key in expected:
            assert child[key] == expected[key]
    assert {k: v for k, v in child.items() if k not in SHELL_BOOKKEEPING} == {k: v for k, v in expected.items() if k not in SHELL_BOOKKEEPING}


def test_cwd_unchanged(container: Path, tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()

    result = run(container, "nn", cwd=work)

    assert result.returncode == 0, result.stderr
    assert (container / ".venv" / "bin" / "nn.cwd").read_text().strip() == str(work.resolve())


@pytest.mark.parametrize("name", ["nn", "ned"])
def test_missing_venv_message(container: Path, name: str) -> None:
    shutil.rmtree(container / ".venv")

    result = run(container, name)

    assert result.returncode == 127
    assert "uv sync" in result.stderr
    assert str(container.resolve()) in result.stderr
    assert "Traceback" not in result.stderr
    assert result.stdout == ""


def test_non_executable_venv_entry(container: Path) -> None:
    (container / ".venv" / "bin" / "nn").chmod(0o644)

    result = run(container, "nn")

    assert result.returncode == 127
    assert "uv sync" in result.stderr
    assert "Traceback" not in result.stderr
    assert result.stdout == ""
