"""Tests for the nn and ned launcher wrappers in launchers/."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
LAUNCHERS_SRC = REPO / "launchers"
BASE_ENV = {"PATH": "/usr/bin:/bin"}
ARGS = ("two words", "", "--flag=x", "-x")
# External commands the wrapper runs on its own (dirname, readlink in launch and _launch.sh); the rest is builtins,
# and the fake entry point calls /usr/bin/env by absolute path.
WRAPPER_EXTERNAL_TOOLS = ("dirname", "readlink")
# Variables the shell may set or update on its own; excluded from the env comparison.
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


# Fake uv. Records its argv and env next to itself as uv.args/uv.env and exits FAKE_UV_STATUS.
FAKE_UV = """#!/bin/sh
printf '%s\\0' "$@" > "$0.args"
/usr/bin/env > "$0.env"
exit ${FAKE_UV_STATUS:-0}
"""


@pytest.fixture
def uv_dir(tmp_path: Path) -> Path:
    """Return a directory holding a fake uv executable, to be put first on PATH."""
    bin_dir = tmp_path / "uvbin"
    bin_dir.mkdir()
    script = bin_dir / "uv"
    script.write_text(FAKE_UV)
    script.chmod(0o755)
    return bin_dir


def run_with_uv(
    container: Path,
    uv_bin: Path,
    name: str,
    uv_status: int,
    child_exit: int = 0,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": f"{uv_bin}:/usr/bin:/bin",
        "FAKE_UV_STATUS": str(uv_status),
        "FAKE_EXIT": str(child_exit),
        **(extra_env or {}),
    }
    return run(container, name, env=env)


def hint_for(container: Path, name: str) -> str:
    return f"{name}: uv.lock is newer than .venv; run 'uv sync' in {container.resolve()}\n"


@pytest.mark.parametrize("name", ["nn", "ned"])
@pytest.mark.parametrize("child_exit", [0, 3])
def test_stale_hint_printed_once_and_exit_code_kept(container: Path, uv_dir: Path, name: str, child_exit: int) -> None:
    result = run_with_uv(container, uv_dir, name, uv_status=1, child_exit=child_exit)

    assert result.returncode == child_exit
    assert result.stderr == hint_for(container, name)
    assert result.stdout == ""


@pytest.mark.parametrize("uv_status", [0, 2, 127])
def test_no_hint_for_other_uv_statuses(container: Path, uv_dir: Path, uv_status: int) -> None:
    result = run_with_uv(container, uv_dir, "nn", uv_status=uv_status, child_exit=5)

    assert result.returncode == 5
    assert result.stderr == ""


def test_no_hint_when_uv_absent_from_path(container: Path, tmp_path: Path) -> None:
    # PATH holds only the external tools the wrapper calls, so no uv is reachable whatever the host has.
    tool_dir = tmp_path / "tools"
    tool_dir.mkdir()
    for tool in WRAPPER_EXTERNAL_TOOLS:
        found = shutil.which(tool)
        assert found is not None, f"{tool} must be installed on the host to build the uv-free PATH"
        (tool_dir / tool).symlink_to(found)
    uv_free_path = str(tool_dir)
    assert shutil.which("uv", path=uv_free_path) is None
    result = run(container, "nn", env={"PATH": uv_free_path, "FAKE_EXIT": "4"})

    assert result.returncode == 4
    assert result.stderr == ""


def test_probe_argv(container: Path, uv_dir: Path) -> None:
    run_with_uv(container, uv_dir, "nn", uv_status=0)

    assert read_args_at(uv_dir / "uv.args") == [
        "sync",
        "--check",
        "--frozen",
        "--project",
        str(container.resolve()),
        "-q",
    ]


def test_probe_runs_without_virtual_env(container: Path, uv_dir: Path) -> None:
    result = run_with_uv(container, uv_dir, "nn", uv_status=0, extra_env={"VIRTUAL_ENV": "/other/venv"})

    assert result.returncode == 0, result.stderr
    probe_env = read_env_at(uv_dir / "uv.env")
    assert "VIRTUAL_ENV" not in probe_env


@pytest.mark.parametrize("name", ["nn", "ned"])
def test_no_probe_when_venv_missing(container: Path, uv_dir: Path, name: str) -> None:
    shutil.rmtree(container / ".venv")

    result = run_with_uv(container, uv_dir, name, uv_status=1)

    assert result.returncode == 127
    assert result.stderr.splitlines() == [f"{name}: {container.resolve()}/.venv/bin/{name} not found; run 'uv sync' in {container.resolve()}"]
    assert not (uv_dir / "uv.args").exists()


def read_args_at(path: Path) -> list[str]:
    return path.read_bytes().decode().split("\0")[:-1]


def read_env_at(path: Path) -> dict[str, str]:
    lines = path.read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line)


def add_six_to_lock(lock_text: str) -> str:
    """Add a dependency on six to the root package and a six package entry, editing only uv.lock.

    The lock is never checked against pyproject.toml by "uv sync --check --frozen", so no download is needed.
    """
    root_source = 'source = { virtual = "." }\n'
    assert lock_text.count(root_source) == 1
    edited = lock_text.replace(
        root_source,
        root_source + 'dependencies = [\n    { name = "six" },\n]\n\n[package.metadata]\nrequires-dist = [{ name = "six" }]\n',
    )
    return edited + SIX_PACKAGE_ENTRY


SIX_SDIST = "https://files.pythonhosted.org/packages/94/e7/b2c673351809dca68a0e064b6af791aa332cf192da575fd474ed7d6f16a2/six-1.17.0.tar.gz"
SIX_WHEEL = "https://files.pythonhosted.org/packages/b7/ce/149a00dd41f10bc29e5921b496af8b574d8413afcd5e30dfa0ed46c2cc5e/six-1.17.0-py2.py3-none-any.whl"
SIX_PACKAGE_ENTRY = f"""
[[package]]
name = "six"
version = "1.17.0"
source = {{ registry = "https://pypi.org/simple" }}
sdist = {{ url = "{SIX_SDIST}", hash = "sha256:ff70335d468e7eb6ec65b95b99d3a2836546063f63acc5171de367e834932a81", size = 34031 }}
wheels = [
    {{ url = "{SIX_WHEEL}", hash = "sha256:4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274", size = 11050 }},
]
"""


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed")
def test_real_uv_detects_changed_lock(tmp_path: Path) -> None:
    """Run the real uv inside a pytest temp project; never in a checkout.

    The re-sync step drops the six entry again (pyproject.toml has no dependencies), so no network or cache is needed.
    """
    uv_path = shutil.which("uv")
    assert uv_path is not None
    project = tmp_path / "q"
    (project / "launchers").mkdir(parents=True)
    for path in LAUNCHERS_SRC.iterdir():
        shutil.copy(path, project / "launchers" / path.name)
    (project / "pyproject.toml").write_text('[project]\nname = "q"\nversion = "0.1.0"\ndependencies = []\n\n[tool.uv]\npackage = false\n')
    base_python = Path(sys.base_prefix) / "bin" / f"python{sys.version_info.major}.{sys.version_info.minor}"
    if not base_python.exists():
        pytest.skip(f"{base_python} does not exist, so uv cannot be pointed at this interpreter")
    home = tmp_path / "home"
    uv_env = {
        "PATH": f"{Path(uv_path).parent}:/usr/bin:/bin",
        "HOME": str(home),
        "XDG_CACHE_HOME": str(tmp_path / "xdg-cache"),
        "XDG_DATA_HOME": str(tmp_path / "xdg-data"),
        "XDG_CONFIG_HOME": str(tmp_path / "xdg-config"),
        "XDG_STATE_HOME": str(tmp_path / "xdg-state"),
        "UV_CACHE_DIR": str(tmp_path / "cache"),
        "UV_LINK_MODE": "copy",
        "UV_NO_CONFIG": "1",
        "UV_PYTHON": str(base_python),
        "UV_PYTHON_DOWNLOADS": "never",
    }

    def sync() -> None:
        subprocess.run(
            [uv_path, "sync", "--offline", "--project", str(project)],
            env=uv_env,
            check=True,
            capture_output=True,
            timeout=120,
        )

    sync()
    bin_dir = project / ".venv" / "bin"
    for name in ("nn", "ned"):
        script = bin_dir / name
        script.write_text(FAKE_ENTRY_POINT)
        script.chmod(0o755)

    def launch(name: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(project / "launchers" / name)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            env=uv_env,
            cwd=tmp_path,
        )

    synced = launch("nn")
    assert synced.returncode == 0, synced.stderr
    assert synced.stderr == ""

    lock = project / "uv.lock"
    lock.write_text(add_six_to_lock(lock.read_text()))
    stale = launch("ned")
    assert stale.stderr == f"ned: uv.lock is newer than .venv; run 'uv sync' in {project.resolve()}\n"

    sync()
    lock.touch()
    fresh = launch("nn")
    assert fresh.stderr == ""
