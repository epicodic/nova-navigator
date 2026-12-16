"""Tests for launchers/install.sh, which links the nn and ned launchers into a bin directory."""

import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
LAUNCHERS_SRC = REPO / "launchers"
NAMES = ("nn", "ned")
ALL_PROJECT_SCRIPTS = ("qa", "dialog_tester", "widget_tester", "ssh_terminal_demo", "local_copy_probe", "gen_reference_files")

# Fake venv entry point. Records its argv next to itself as <name>.args and exits 0.
FAKE_ENTRY_POINT = """#!/bin/sh
printf '%s\\0' "$@" > "$0.args"
exit 0
"""


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Return a fake nova-navigator checkout with launchers/ (including install.sh) and a fake .venv/bin/{nn,ned}."""
    root = tmp_path / "nova-navigator"
    shutil.copytree(LAUNCHERS_SRC, root / "launchers")
    venv_bin = root / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    for name in NAMES:
        script = venv_bin / name
        script.write_text(FAKE_ENTRY_POINT)
        script.chmod(0o755)
    return root


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """Return a temporary HOME; tests never touch the real one."""
    path = tmp_path / "home"
    path.mkdir()
    return path


def run_install(
    checkout: Path,
    home: Path,
    *args: str,
    path: str = "/usr/bin:/bin",
) -> subprocess.CompletedProcess[str]:
    env = {"PATH": path, "HOME": str(home)}
    return subprocess.run(
        [str(checkout / "launchers" / "install.sh"), *args],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env=env,
        cwd=checkout.parent,
    )


def listing(directory: Path) -> list[str]:
    return sorted(entry.name for entry in directory.iterdir())


def test_installs_exactly_nn_and_ned(checkout: Path, home: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"

    result = run_install(checkout, home, "--bin-dir", str(bin_dir))

    assert result.returncode == 0, result.stderr
    assert listing(bin_dir) == ["ned", "nn"]
    for name in ALL_PROJECT_SCRIPTS:
        assert not (bin_dir / name).exists()


@pytest.mark.parametrize("name", NAMES)
def test_link_is_symlink_to_checkout_launcher(checkout: Path, home: Path, tmp_path: Path, name: str) -> None:
    bin_dir = tmp_path / "bin"

    result = run_install(checkout, home, "--bin-dir", str(bin_dir))

    assert result.returncode == 0, result.stderr
    link = bin_dir / name
    assert link.is_symlink()
    assert link.resolve() == (checkout / "launchers" / name).resolve()


def test_stdout_reports_each_link(checkout: Path, home: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"

    result = run_install(checkout, home, "--bin-dir", str(bin_dir), path=f"{bin_dir}:/usr/bin:/bin")

    launchers = (checkout / "launchers").resolve()
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        f"linked {bin_dir}/nn -> {launchers}/nn",
        f"linked {bin_dir}/ned -> {launchers}/ned",
    ]


def test_creates_missing_bin_dir(checkout: Path, home: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "deep" / "nested" / "bin"
    assert not bin_dir.exists()

    result = run_install(checkout, home, "--bin-dir", str(bin_dir))

    assert result.returncode == 0, result.stderr
    assert listing(bin_dir) == ["ned", "nn"]


def test_second_run_is_idempotent(checkout: Path, home: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    first = run_install(checkout, home, "--bin-dir", str(bin_dir))

    second = run_install(checkout, home, "--bin-dir", str(bin_dir))

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert second.stdout == first.stdout
    assert listing(bin_dir) == ["ned", "nn"]
    for name in NAMES:
        assert (bin_dir / name).resolve() == (checkout / "launchers" / name).resolve()


def test_stale_symlink_is_repointed(checkout: Path, home: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "nn").symlink_to(tmp_path / "elsewhere" / "nn")

    result = run_install(checkout, home, "--bin-dir", str(bin_dir))

    assert result.returncode == 0, result.stderr
    assert (bin_dir / "nn").resolve() == (checkout / "launchers" / "nn").resolve()


@pytest.mark.parametrize("foreign", NAMES)
def test_refuses_to_replace_regular_file(checkout: Path, home: Path, tmp_path: Path, foreign: str) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / foreign).write_text("not ours\n")

    result = run_install(checkout, home, "--bin-dir", str(bin_dir))

    assert result.returncode != 0
    assert foreign in result.stderr
    assert "Traceback" not in result.stderr
    assert (bin_dir / foreign).read_text() == "not ours\n"
    assert not (bin_dir / foreign).is_symlink()
    assert listing(bin_dir) == [foreign]


def test_refusal_changes_nothing_else(checkout: Path, home: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "ned").write_text("not ours\n")

    result = run_install(checkout, home, "--bin-dir", str(bin_dir))

    assert result.returncode != 0
    assert result.stdout == ""
    assert not (bin_dir / "nn").exists()


@pytest.mark.parametrize("args", [["--bin-dir"], ["--bogus"], ["stray-positional"]])
def test_bad_arguments_fail_without_changes(checkout: Path, home: Path, args: list[str]) -> None:
    result = run_install(checkout, home, *args)

    assert result.returncode != 0
    assert result.stderr != ""
    assert "Traceback" not in result.stderr
    assert listing(home) == []


def test_empty_bin_dir_is_rejected(checkout: Path, home: Path) -> None:
    result = run_install(checkout, home, "--bin-dir", "")

    assert result.returncode == 2
    assert "--bin-dir" in result.stderr
    assert "Traceback" not in result.stderr
    assert result.stdout == ""
    assert listing(home) == []


def test_symlink_to_directory_is_replaced_not_entered(checkout: Path, home: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    target = tmp_path / "elsewhere" / "dir"
    target.mkdir(parents=True)
    (target / "keep.txt").write_text("untouched\n")
    (bin_dir / "nn").symlink_to(target, target_is_directory=True)

    result = run_install(checkout, home, "--bin-dir", str(bin_dir))

    assert result.returncode == 0, result.stderr
    assert (bin_dir / "nn").is_symlink()
    assert (bin_dir / "nn").resolve() == (checkout / "launchers" / "nn").resolve()
    assert listing(target) == ["keep.txt"]
    assert (target / "keep.txt").read_text() == "untouched\n"
    assert not (target / "nn").exists()


def test_default_dir_is_home_local_bin(checkout: Path, home: Path) -> None:
    result = run_install(checkout, home)

    assert result.returncode == 0, result.stderr
    bin_dir = home / ".local" / "bin"
    assert listing(bin_dir) == ["ned", "nn"]
    for name in NAMES:
        assert (bin_dir / name).resolve() == (checkout / "launchers" / name).resolve()


def test_path_missing_warns_on_stderr_and_exits_zero(checkout: Path, home: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"

    result = run_install(checkout, home, "--bin-dir", str(bin_dir), path="/usr/bin:/bin")

    assert result.returncode == 0, result.stderr
    assert "not in PATH" in result.stderr
    assert str(bin_dir) in result.stderr
    assert listing(bin_dir) == ["ned", "nn"]


def test_path_present_no_warning(checkout: Path, home: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"

    result = run_install(checkout, home, "--bin-dir", str(bin_dir), path=f"/usr/bin:{bin_dir}:/bin")

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


def test_installed_link_on_path_launches_venv_entry(checkout: Path, home: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    path = f"{bin_dir}:/usr/bin:/bin"
    install = run_install(checkout, home, "--bin-dir", str(bin_dir), path=path)
    assert install.returncode == 0, install.stderr

    result = subprocess.run(
        ["nn", "via-path"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={"PATH": path, "HOME": str(home)},
        cwd=tmp_path,
    )

    assert result.returncode == 0, result.stderr
    raw = (checkout / ".venv" / "bin" / "nn.args").read_bytes()
    assert raw.decode().split("\0")[:-1] == ["via-path"]
