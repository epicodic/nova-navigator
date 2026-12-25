"""Tests for SSHFilesystem using injected mock paramiko clients."""

from __future__ import annotations

import errno
import os
import shlex
import socket
import subprocess
from pathlib import Path
from unittest.mock import ANY, MagicMock, patch

import paramiko
import pytest

from nova_navigator.remotes.known_hosts import KnownHostsLocations
from nova_navigator.vfs.filesystems.ssh import (
    _PROBE_COMMAND,
    SSHFilesystem,
    _build_list_command,
    _CaptureUnknownHostPolicy,
    _parse_stat_output,
    _quote_path,
    _sftp_path,
)
from nova_navigator.vfs.types import Stat

# ── helpers ───────────────────────────────────────────────────────────────────


def _stat_record(
    name: str,
    size: int = 100,
    perms: str = "644",
    owner: str = "user",
    mtime: float = 1000.0,
    atime: float = 1001.0,
    ctime: float = 1002.0,
    ftype: str = "regular file",
) -> bytes:
    """Return one NUL-terminated eight-field ``stat --printf`` record."""
    fields = [str(size), perms, owner, str(int(mtime)), str(int(atime)), str(int(ctime)), ftype]
    return b"".join(f.encode() + b"\0" for f in fields) + os.fsencode(name) + b"\0"


def _make_fs(cwd: str = "/home/user", login_dir: str | None = "/home/user") -> tuple[SSHFilesystem, MagicMock, MagicMock]:
    """Return (fs, mock_ssh, mock_sftp) with no real network activity; ``login_dir=None`` makes ``normalize`` fail."""
    mock_ssh = MagicMock(spec=paramiko.SSHClient)
    mock_sftp = MagicMock(spec=paramiko.SFTPClient)
    mock_ssh.open_sftp.return_value = mock_sftp
    mock_sftp.getcwd.return_value = cwd
    if login_dir is None:
        mock_sftp.normalize.side_effect = OSError("no realpath")
    else:
        mock_sftp.normalize.return_value = login_dir
    fs = SSHFilesystem("localhost", ssh_client=mock_ssh)
    return fs, mock_ssh, mock_sftp


def _set_exec_output(mock_ssh: MagicMock, output: bytes) -> None:
    """Configure mock_ssh.exec_command to return *output* as raw stdout bytes."""
    stdout = MagicMock()
    stdout.read.return_value = output + _END_MARK
    stdout.channel.recv_exit_status.return_value = 0
    stderr = MagicMock()
    stderr.read.return_value = b""
    mock_ssh.exec_command.return_value = (MagicMock(), stdout, stderr)


_END_MARK = b"//end\0"  # what the listing and probe scripts print after their last record


def _exec_result(stdout: bytes = b"", exit_code: int = 0, stderr: str = "", ran: bool = True) -> tuple[MagicMock, MagicMock, MagicMock]:
    """One ``exec_command`` result: (stdin, stdout, stderr) with the given output, exit status and stderr text.

    With *ran* the script came to its end, so its end mark follows *stdout*.
    """
    out = MagicMock()
    out.read.return_value = stdout + _END_MARK if ran else stdout
    out.channel.recv_exit_status.return_value = exit_code
    err = MagicMock()
    err.read.return_value = stderr.encode()
    return MagicMock(), out, err


def _set_exec_error(mock_ssh: MagicMock, exit_code: int, stderr_text: str) -> None:
    """Configure mock_ssh.exec_command to simulate a failed command (empty stdout)."""
    stdout = MagicMock()
    stdout.read.return_value = _END_MARK
    stdout.channel.recv_exit_status.return_value = exit_code
    stderr = MagicMock()
    stderr.read.return_value = stderr_text.encode()
    mock_ssh.exec_command.return_value = (MagicMock(), stdout, stderr)


# ── _parse_stat_output ────────────────────────────────────────────────────────


def test_parse_stat_output_regular_file() -> None:
    line = _stat_record("file.txt", size=42, perms="644", mtime=1234.0, ftype="regular file")
    entries = _parse_stat_output(line)
    assert "file.txt" in entries
    e = entries["file.txt"]
    assert e.size == 42
    assert e.permissions == 0o644
    assert e.modified_time == 1234.0
    assert e.is_directory is False
    assert e.is_symlink is False


def test_parse_stat_output_directory() -> None:
    line = _stat_record("subdir", ftype="directory")
    entries = _parse_stat_output(line)
    assert entries["subdir"].is_directory is True
    assert entries["subdir"].is_symlink is False


def test_parse_stat_output_symlink() -> None:
    line = _stat_record("link.txt", ftype="symbolic link")
    entries = _parse_stat_output(line)
    assert entries["link.txt"].is_symlink is True
    assert entries["link.txt"].is_directory is False


@pytest.mark.parametrize(
    "name",
    ["a,b", "a\nb", "a b", "-dash", "--", ",", " lead", "trail ", "a\r\n", "ünï"],
)
def test_parse_stat_output_awkward_names(name: str) -> None:
    entries = _parse_stat_output(_stat_record("first") + _stat_record(name) + _stat_record("last"))
    assert set(entries) == {"first", name, "last"}
    assert entries[name].name == name


def test_parse_stat_output_non_utf8_name_uses_surrogateescape() -> None:
    entries = _parse_stat_output(_stat_record("bad\udcff"))
    assert list(entries) == ["bad\udcff"]
    assert os.fsencode("bad\udcff") == b"bad\xff"


def test_parse_stat_output_strips_dot_slash_prefix_once() -> None:
    record = _stat_record("x")
    raw = record[: -len(b"x\0")] + b"././/y\0"
    assert list(_parse_stat_output(raw)) == [".//y"]


def test_parse_stat_output_drops_truncated_trailing_record() -> None:
    output = _stat_record("a") + _stat_record("b")
    fields = output.split(b"\0")
    truncated = b"\0".join(fields[:12]) + b"\0"  # 8 + 4 fields
    assert list(_parse_stat_output(truncated)) == ["a"]


def test_parse_stat_output_drops_partial_trailing_field() -> None:
    output = _stat_record("a") + _stat_record("b")
    assert list(_parse_stat_output(output[:-3])) == ["a"]


def test_parse_stat_output_stops_at_unparsable_record() -> None:
    bad = b"notanumber\0" + _stat_record("b")[len(b"100\0") :]
    assert list(_parse_stat_output(_stat_record("a") + bad + _stat_record("c"))) == ["a"]


def test_parse_stat_output_empty_bytes() -> None:
    assert _parse_stat_output(b"") == {}


def test_parse_stat_output_multiple_entries() -> None:
    output = _stat_record("a.txt") + _stat_record("b.txt", size=200) + _stat_record("c", ftype="directory")
    entries = _parse_stat_output(output)
    assert len(entries) == 3
    assert entries["b.txt"].size == 200


# ── _build_list_command ───────────────────────────────────────────────────────

_HOSTILE_PATHS = [
    "/data/a b",
    "/data/it's",
    '/data/say "hi"',
    "/data/$HOME",
    "/data/a;b",
    "/data/*",
    "/data/`id`",
    "/data/a\nb",
    "/data/-dash",
    "/data/x; touch /data/pwned; #",
]


@pytest.mark.parametrize("path", _HOSTILE_PATHS)
def test_build_list_command_quotes_path(path: str) -> None:
    command = _build_list_command(path, follow_symlinks=False)
    outer = shlex.split(command)
    assert outer[:2] == ["sh", "-c"]
    assert len(outer) == 3
    assert shlex.split(outer[2].removeprefix("LC_ALL=C; export LC_ALL\n"))[:3] == ["cd", "--", path]


@pytest.mark.parametrize("follow", [True, False])
def test_build_list_command_follow_flag(follow: bool) -> None:
    script = shlex.split(_build_list_command("/data/d", follow_symlinks=follow))[2]
    assert ("stat -L --printf" in script) is follow
    assert ("stat --printf" in script) is (not follow)
    assert "\\0" in script
    assert "-- {}" in script


@pytest.mark.parametrize("raw", [b"/data/bad\xffdir", b"/data/nl\n", b"/data/\xff\n\n", b"/data/it's \xfe$x", b"/data/plain"])
def test_quote_path_is_ascii_and_evaluates_to_exact_bytes(raw: bytes) -> None:
    prelude, word = _quote_path(os.fsdecode(raw))
    assert (prelude + word).isascii()
    result = subprocess.run(["sh", "-c", f"{prelude}\nprintf %s {word}"], capture_output=True, check=True)
    assert result.stdout == raw


def test_quote_path_valid_utf8_uses_shlex_quote() -> None:
    assert _quote_path("/data/a b") == ("", shlex.quote("/data/a b"))
    assert _quote_path("/data/\u00e4") == ("", shlex.quote("/data/\u00e4"))


@pytest.mark.parametrize("name", ["-dash", "--"])
def test_build_list_command_relative_dash_path_lists(tmp_path: Path, name: str) -> None:
    (tmp_path / name).mkdir()
    (tmp_path / name / "inner").write_text("x")
    command = _build_list_command(name, follow_symlinks=False)
    result = subprocess.run(shlex.split(command), cwd=tmp_path, capture_output=True, check=True)
    assert b"inner" in result.stdout


def test_build_list_command_non_utf8_path_is_ascii() -> None:
    assert _build_list_command(os.fsdecode(b"/data/bad\xff\n"), follow_symlinks=True).isascii()


def test_sftp_path_encodes_surrogates_back_to_original_bytes() -> None:
    fs, _, _ = _make_fs()
    assert _sftp_path(fs.path(os.fsdecode(b"/home/bad\xff"))) == b"/home/bad\xff"


# ── __init__ ──────────────────────────────────────────────────────────────────


def test_init_with_injected_client() -> None:
    fs, mock_ssh, mock_sftp = _make_fs()
    mock_ssh.connect.assert_called_once_with("localhost", port=22, username=None, key_filename=None, password=None)
    mock_ssh.open_sftp.assert_called_once()
    assert fs._ssh_client is mock_ssh
    assert fs._sftp_client is mock_sftp


def test_init_creates_new_client_when_none_provided(tmp_path: Path) -> None:
    mock_ssh = MagicMock(spec=paramiko.SSHClient)
    mock_sftp = MagicMock(spec=paramiko.SFTPClient)
    mock_ssh.open_sftp.return_value = mock_sftp
    sock = MagicMock(spec=socket.socket)
    with (
        patch("nova_navigator.vfs.filesystems.ssh.paramiko.SSHClient", return_value=mock_ssh),
        patch("nova_navigator.vfs.filesystems.ssh._open_tcp", return_value=sock),
    ):
        SSHFilesystem("remotehost", port=2222, known_hosts=KnownHostsLocations.under(tmp_path / "h", tmp_path / "e"))
    mock_ssh.load_system_host_keys.assert_not_called()
    mock_ssh.load_host_keys.assert_not_called()
    mock_ssh.save_host_keys.assert_not_called()
    mock_ssh.get_host_keys.assert_called()
    policy = mock_ssh.set_missing_host_key_policy.call_args.args[0]
    assert isinstance(policy, _CaptureUnknownHostPolicy)
    assert not isinstance(policy, paramiko.AutoAddPolicy)
    mock_ssh.connect.assert_called_once_with("remotehost", port=2222, username=None, key_filename=None, password=None, sock=sock, timeout=ANY, banner_timeout=ANY, auth_timeout=ANY)


# ── identity ──────────────────────────────────────────────────────────────────


def test_eq_same_ssh_client() -> None:
    fs1, mock_ssh, _ = _make_fs()
    fs2 = SSHFilesystem("localhost", ssh_client=mock_ssh)
    assert fs1 == fs2


def test_eq_different_ssh_client() -> None:
    fs1, _, _ = _make_fs()
    fs2, _, _ = _make_fs()
    assert fs1 != fs2


def test_eq_non_instance() -> None:
    fs, _, _ = _make_fs()
    assert fs != "not a filesystem"


def test_hash_is_consistent() -> None:
    fs, mock_ssh, _ = _make_fs()
    assert hash(fs) == hash(mock_ssh)


# ── navigation ────────────────────────────────────────────────────────────────


def test_is_same_device_always_false() -> None:
    fs, _, _ = _make_fs()
    p = fs.path("/a")
    assert fs.is_same_device(p, p) is False


def test_cwd_returns_sftp_getcwd() -> None:
    fs, _, _ = _make_fs(cwd="/remote/dir")
    assert str(fs.cwd().path) == "/remote/dir"


def test_cwd_falls_back_to_root_when_none() -> None:
    fs, _, mock_sftp = _make_fs()
    mock_sftp.getcwd.return_value = None
    assert str(fs.cwd().path) == "/"


def test_home_is_the_login_directory() -> None:
    fs, _, mock_sftp = _make_fs(login_dir="/srv/users/alice")
    assert str(fs.home().path) == "/srv/users/alice"
    mock_sftp.normalize.assert_called_once_with(".")


def test_home_falls_back_to_root_without_a_login_directory() -> None:
    fs, _, _ = _make_fs(login_dir=None)
    assert str(fs.home().path) == "/"


# ── _dir_stat / iterdir ───────────────────────────────────────────────────────


def test_dir_stat_parses_exec_command_output() -> None:
    fs, mock_ssh, _ = _make_fs()
    output = _stat_record("a.txt") + _stat_record("b.txt", size=50)
    _set_exec_output(mock_ssh, output)
    result = fs._dir_stat("/home/user", follow_symlinks=False)
    assert set(result.keys()) == {"a.txt", "b.txt"}


def test_dir_stat_raises_permission_error_on_exit_120() -> None:
    fs, mock_ssh, _ = _make_fs()
    _set_exec_error(mock_ssh, exit_code=120, stderr_text="")
    with pytest.raises(PermissionError):
        fs._dir_stat("/restricted", follow_symlinks=False)


def test_dir_stat_returns_empty_for_missing_directory() -> None:
    fs, mock_ssh, mock_sftp = _make_fs()
    mock_sftp.stat.side_effect = FileNotFoundError
    _set_exec_error(mock_ssh, exit_code=121, stderr_text="")
    assert fs._dir_stat("/missing", follow_symlinks=False) == {}


def test_dir_stat_parses_partial_output_with_nonzero_exit() -> None:
    fs, mock_ssh, _ = _make_fs()
    _set_exec_output(mock_ssh, _stat_record("ok.txt"))
    mock_ssh.exec_command.return_value[1].channel.recv_exit_status.return_value = 1
    assert set(fs._dir_stat("/home/user", follow_symlinks=True)) == {"ok.txt"}


def test_dir_stat_decodes_non_utf8_stderr_without_raising() -> None:
    fs, mock_ssh, _ = _make_fs()
    _set_exec_error(mock_ssh, exit_code=1, stderr_text="")
    mock_ssh.exec_command.return_value[2].read.return_value = b"stat: bad\xff: Permission denied\n"
    with pytest.raises(PermissionError):
        fs._dir_stat("/restricted", follow_symlinks=False)


def test_dir_stat_raises_permission_error_when_cd_fails() -> None:
    fs, mock_ssh, _ = _make_fs()
    _set_exec_error(mock_ssh, exit_code=1, stderr_text="cd: /restricted: Permission denied\n")
    with pytest.raises(PermissionError):
        fs._dir_stat("/restricted", follow_symlinks=False)


def test_dir_stat_exit_zero_with_empty_output_is_an_empty_directory() -> None:
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.return_value = _exec_result()
    assert fs._dir_stat("/home/user/empty", follow_symlinks=False) == {}
    assert mock_ssh.exec_command.call_count == 1  # no probe: an empty listing proves nothing about the tools
    assert fs._listing_via_sftp is False


def test_dir_stat_exit_zero_with_empty_output_and_error_text_is_unexplained_and_probes() -> None:
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.side_effect = [_exec_result(exit_code=0, stderr="stat: unrecognized option: printf\n"), _exec_result(exit_code=0)]
    entry = _parse_stat_output(_stat_record("x"))["x"]
    with patch.object(fs, "_sftp_dir_stat", return_value={"x": entry}) as sftp_listing:
        assert fs._dir_stat("/d", follow_symlinks=False) == {"x": entry}
    sftp_listing.assert_called_once_with("/d", False)
    assert mock_ssh.exec_command.call_args_list[1].args == (_PROBE_COMMAND,)
    assert fs._listing_via_sftp is True


def test_dir_stat_exit_zero_with_empty_output_and_blank_stderr_is_an_empty_directory() -> None:
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.return_value = _exec_result(exit_code=0, stderr="\n  \n")
    assert fs._dir_stat("/d", follow_symlinks=False) == {}
    assert mock_ssh.exec_command.call_count == 1


def test_dir_stat_unexplained_failure_on_a_gnu_host_raises_oserror_and_is_not_cached() -> None:
    fs, mock_ssh, _ = _make_fs()
    probe_ok = _exec_result(_stat_record("/", ftype="directory"))
    mock_ssh.exec_command.side_effect = [_exec_result(exit_code=1, stderr="boom\nsecond line\n"), probe_ok]
    with pytest.raises(OSError, match="boom") as info:
        fs._dir_stat("/d", follow_symlinks=False)
    assert info.value.errno == errno.EIO
    assert mock_ssh.exec_command.call_args_list[1].args == (_PROBE_COMMAND,)
    assert fs._listing_via_sftp is False
    assert ("/d", False) not in fs._stat_cache


def test_dir_stat_after_gnu_success_does_not_probe_again() -> None:
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.side_effect = [_exec_result(_stat_record("a.txt")), _exec_result(exit_code=1, stderr="odd")]
    assert set(fs._dir_stat("/ok", follow_symlinks=False)) == {"a.txt"}
    with pytest.raises(OSError, match="odd"):
        fs._dir_stat("/bad", follow_symlinks=False)
    assert mock_ssh.exec_command.call_count == 2


def test_dir_stat_switches_to_sftp_once_when_the_probe_fails() -> None:
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.side_effect = [_exec_result(exit_code=1, stderr="stat: illegal option -- -\n"), _exec_result(exit_code=1, stderr="stat: illegal option -- -\n")]
    entry = _parse_stat_output(_stat_record("x"))["x"]
    with patch.object(fs, "_sftp_dir_stat", return_value={"x": entry}) as sftp_listing:
        assert fs._dir_stat("/d", follow_symlinks=False) == {"x": entry}
        sftp_listing.assert_called_once_with("/d", False)
        assert fs._listing_via_sftp is True
        assert fs._dir_stat("/e", follow_symlinks=True) == {"x": entry}
    assert mock_ssh.exec_command.call_count == 2  # the list command and the probe; nothing after the switch
    assert sftp_listing.call_count == 2


@pytest.mark.parametrize("probe_stdout", [b"", b"garbage"])
def test_dir_stat_probe_needs_exit_zero_and_one_parsable_record(probe_stdout: bytes) -> None:
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.side_effect = [_exec_result(exit_code=1), _exec_result(probe_stdout, exit_code=0)]
    with patch.object(fs, "_sftp_dir_stat", return_value={}):
        fs._dir_stat("/d", follow_symlinks=False)
    assert fs._listing_via_sftp is True


def test_dir_stat_probe_refused_on_a_live_transport_switches_to_sftp() -> None:
    """DEC-32: the list command fails unexplained and the probe's exec request is refused on a live transport."""
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.get_transport.return_value.is_active.return_value = True
    mock_ssh.exec_command.side_effect = [_exec_result(exit_code=1, stderr="odd\n"), paramiko.SSHException("Channel closed.")]
    with patch.object(fs, "_sftp_dir_stat", return_value={}) as sftp_listing:
        fs._dir_stat("/d", follow_symlinks=False)
    sftp_listing.assert_called_once_with("/d", False)
    assert fs._listing_via_sftp is True


_DANGLING = "stat: cannot statx './a': No such file or directory\nstat: cannot statx './b': Too many levels of symbolic links\n"


def test_dir_stat_only_dangling_link_errors_list_empty_without_a_probe() -> None:
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.side_effect = [_exec_result(exit_code=1, stderr=_DANGLING)]
    assert fs._dir_stat("/d", follow_symlinks=True) == {}
    assert mock_ssh.exec_command.call_count == 1
    assert fs._listing_via_sftp is False
    assert fs._stat_cache[("/d", True)] == {}


def test_dir_stat_dangling_link_errors_beside_a_permission_error_raise() -> None:
    fs, mock_ssh, _ = _make_fs()
    stderr = "stat: cannot statx './a': No such file or directory\nstat: cannot statx './b': Permission denied\n"
    mock_ssh.exec_command.side_effect = [_exec_result(exit_code=1, stderr=stderr)]
    with pytest.raises(PermissionError):
        fs._dir_stat("/d", follow_symlinks=True)
    assert ("/d", True) not in fs._stat_cache


def test_dir_stat_dangling_link_errors_beside_another_error_raise() -> None:
    fs, mock_ssh, _ = _make_fs()
    stderr = "stat: cannot statx './a': No such file or directory\nfind: something else broke\n"
    mock_ssh.exec_command.side_effect = [_exec_result(exit_code=1, stderr=stderr), _exec_result(_stat_record("/", ftype="directory"))]
    with pytest.raises(OSError, match="cannot statx") as info:
        fs._dir_stat("/d", follow_symlinks=True)
    assert info.value.errno == errno.EIO
    assert ("/d", True) not in fs._stat_cache


def test_dir_stat_dangling_link_errors_without_follow_are_not_special() -> None:
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.side_effect = [_exec_result(exit_code=1, stderr=_DANGLING), _exec_result(_stat_record("/", ftype="directory"))]
    with pytest.raises(OSError, match="No such file"):
        fs._dir_stat("/d", follow_symlinks=False)


@pytest.mark.parametrize("follow", [True, False])
def test_listing_and_probe_commands_run_in_the_c_locale(follow: bool) -> None:
    assert "LC_ALL=C; export LC_ALL\n" in shlex.split(_build_list_command("/d", follow))[2]
    assert "LC_ALL=C; export LC_ALL\n" in shlex.split(_PROBE_COMMAND)[2]
    assert "LC_ALL=C; export LC_ALL\n" in shlex.split(_build_list_command("/d\xff", follow))[2]


def test_dir_stat_exit_minus_one_without_output_probes_and_switches() -> None:
    """A server that accepts the exec request and then closes the channel without an exit status (an SFTP-only account)."""
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.side_effect = [_exec_result(exit_code=-1, ran=False), _exec_result(exit_code=-1, ran=False)]
    with patch.object(fs, "_sftp_dir_stat", return_value={}):
        fs._dir_stat("/d", follow_symlinks=False)
    assert fs._listing_via_sftp is True


def test_dir_stat_unparsable_stdout_is_not_an_empty_listing() -> None:
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.side_effect = [_exec_result(b"usage: stat [-f] file", exit_code=1), _exec_result(exit_code=1)]
    with patch.object(fs, "_sftp_dir_stat", return_value={}) as sftp_listing:
        fs._dir_stat("/d", follow_symlinks=False)
    sftp_listing.assert_called_once_with("/d", False)


def test_dir_stat_probe_transport_error_is_oserror_and_does_not_switch() -> None:
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.get_transport.return_value.is_active.return_value = False
    mock_ssh.exec_command.side_effect = [_exec_result(exit_code=1), paramiko.SSHException("gone")]
    with pytest.raises(OSError, match="gone"):
        fs._dir_stat("/d", follow_symlinks=False)
    assert fs._listing_via_sftp is False


def test_dir_stat_refused_exec_on_a_live_transport_switches_to_sftp_without_probe() -> None:
    """DEC-32: a refused exec request (SFTP-only account) counts as GNU tools unavailable."""
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.side_effect = paramiko.SSHException("Channel closed.")
    mock_ssh.get_transport.return_value.is_active.return_value = True
    with patch.object(fs, "_sftp_dir_stat", return_value={}) as sftp_listing:
        fs._dir_stat("/d", follow_symlinks=False)
    sftp_listing.assert_called_once_with("/d", False)
    assert fs._listing_via_sftp is True
    assert mock_ssh.exec_command.call_count == 1


@pytest.mark.parametrize("transport_is_none", [False, True])
def test_dir_stat_exec_error_on_a_dead_transport_is_oserror_and_does_not_switch(transport_is_none: bool) -> None:
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.side_effect = paramiko.SSHException("Channel closed.")
    if transport_is_none:
        mock_ssh.get_transport.return_value = None
    else:
        mock_ssh.get_transport.return_value.is_active.return_value = False
    with pytest.raises(OSError, match="Channel closed"):
        fs._dir_stat("/d", follow_symlinks=False)
    assert fs._listing_via_sftp is False


# ── no answer is not an empty directory ───────────────────────────────────────


def test_dir_stat_exit_zero_without_the_end_mark_is_not_an_empty_directory() -> None:
    """A forced command answers the exec request instead of the script and exits 0 without any output."""
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.side_effect = [_exec_result(ran=False), _exec_result(ran=False)]
    entry = _parse_stat_output(_stat_record("x"))["x"]
    with patch.object(fs, "_sftp_dir_stat", return_value={"x": entry}) as sftp_listing:
        assert fs._dir_stat("/d", follow_symlinks=False) == {"x": entry}
    sftp_listing.assert_called_once_with("/d", False)


@pytest.mark.parametrize(
    "output",
    [b"", _stat_record("a"), _stat_record("a")[:-4]],
    ids=["nothing", "whole-records", "half-a-record"],
)
def test_dir_stat_output_cut_off_on_a_gnu_host_raises_and_is_not_cached(output: bytes) -> None:
    fs, mock_ssh, _ = _make_fs()
    fs._gnu_confirmed = True
    mock_ssh.exec_command.return_value = _exec_result(output, ran=False)
    with pytest.raises(OSError, match="listing command failed") as info:
        fs._dir_stat("/d", follow_symlinks=False)
    assert info.value.errno == errno.EIO
    assert ("/d", False) not in fs._stat_cache


def test_dir_stat_cut_off_output_with_dangling_link_errors_is_not_an_empty_directory() -> None:
    fs, mock_ssh, _ = _make_fs()
    fs._gnu_confirmed = True
    mock_ssh.exec_command.return_value = _exec_result(exit_code=1, stderr=_DANGLING, ran=False)
    with pytest.raises(OSError, match="cannot statx"):
        fs._dir_stat("/d", follow_symlinks=True)
    assert ("/d", True) not in fs._stat_cache


def test_dir_stat_connection_lost_during_the_probe_is_oserror_and_does_not_switch() -> None:
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.get_transport.return_value.is_active.return_value = False
    mock_ssh.exec_command.side_effect = [_exec_result(ran=False), _exec_result(exit_code=-1, ran=False)]
    with pytest.raises(OSError, match="listing command failed"):
        fs._dir_stat("/d", follow_symlinks=False)
    assert fs._listing_via_sftp is False


def test_dir_stat_ignores_what_is_printed_after_the_end_mark() -> None:
    """A forced command or an audit wrapper runs the script and then prints something of its own."""
    fs, mock_ssh, _ = _make_fs()
    mock_ssh.exec_command.return_value = _exec_result(_stat_record("x") + _END_MARK + b"session recorded\n", ran=False)
    assert list(fs._dir_stat("/d", follow_symlinks=False)) == ["x"]
    assert fs._listing_via_sftp is False
    assert mock_ssh.exec_command.call_count == 1  # no probe


# ── the shell finds no directory ──────────────────────────────────────────────


def test_dir_stat_below_an_unsearchable_directory_raises_permission_error() -> None:
    fs, mock_ssh, mock_sftp = _make_fs()
    mock_sftp.stat.side_effect = PermissionError(13, "Permission denied")
    _set_exec_error(mock_ssh, exit_code=121, stderr_text="")
    with pytest.raises(PermissionError):
        fs._dir_stat("/locked/inner", follow_symlinks=False)
    assert ("/locked/inner", False) not in fs._stat_cache


@pytest.mark.parametrize(
    "path",
    [
        "/" + "n" * 256,
        "/" + "n" * 256 + "/inner",
        "/d/" + "\u00e9" * 128,  # 128 characters, 256 bytes
        "/d/" + "\udcff" * 256,  # undecodable bytes, sent as they were
    ],
    ids=["last", "middle", "multi-byte", "non-utf8"],
)
def test_dir_stat_is_empty_for_a_name_too_long_to_exist(path: str) -> None:
    fs, mock_ssh, mock_sftp = _make_fs()
    mock_sftp.stat.side_effect = OSError("Failure")
    _set_exec_error(mock_ssh, exit_code=121, stderr_text="")
    assert fs._dir_stat(path, follow_symlinks=False) == {}


@pytest.mark.parametrize(
    "path",
    ["/mnt/stale", "/" + "n" * 255, "/d/" + "\udcff" * 255, "/" + "/".join(["n" * 200] * 3)],
    ids=["short", "longest-name", "longest-non-utf8-name", "long-path-of-short-names"],
)
def test_dir_stat_server_failure_to_look_is_oserror_and_not_cached(path: str) -> None:
    """A stale handle, a dead mount or an I/O error: the directory may well have entries."""
    fs, mock_ssh, mock_sftp = _make_fs()
    mock_sftp.stat.side_effect = [OSError("Failure"), MagicMock()]  # the session still answers
    _set_exec_error(mock_ssh, exit_code=121, stderr_text="")
    with pytest.raises(OSError, match="Failure"):
        fs._dir_stat(path, follow_symlinks=False)
    assert (path, False) not in fs._stat_cache


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (OSError("Socket is closed"), "Socket is closed"),
        (EOFError(), "SSH connection lost"),
        (paramiko.SSHException("Server connection dropped"), "Server connection dropped"),
    ],
    ids=["closed-channel", "end-of-stream", "dropped"],
)
def test_dir_stat_connection_lost_while_confirming_is_oserror_and_not_cached(error: Exception, message: str) -> None:
    fs, mock_ssh, mock_sftp = _make_fs()
    mock_sftp.stat.side_effect = error  # every request fails from now on
    _set_exec_error(mock_ssh, exit_code=121, stderr_text="")
    with pytest.raises(OSError, match=message):
        fs._dir_stat("/d", follow_symlinks=False)
    assert ("/d", False) not in fs._stat_cache


# ── stat ──────────────────────────────────────────────────────────────────────


def test_stat_root_path() -> None:
    fs, _, _ = _make_fs()
    s = fs.stat(fs.path("/"))
    assert s.is_directory is True


# ── read / write ──────────────────────────────────────────────────────────────


def test_read_opens_sftp_file() -> None:
    fs, _, mock_sftp = _make_fs()
    vp = fs.path("/home/user/data.bin")
    fs.read(vp)
    mock_sftp.open.assert_called_once_with(b"/home/user/data.bin", "rb")


def test_write_opens_sftp_file() -> None:
    fs, _, mock_sftp = _make_fs()
    vp = fs.path("/home/user/out.bin")
    fs.write(vp)
    mock_sftp.open.assert_called_once_with(b"/home/user/out.bin", "wb")


# ── mutating operations ───────────────────────────────────────────────────────


def test_remove_calls_sftp_remove() -> None:
    fs, _, mock_sftp = _make_fs()
    vp = fs.path("/home/user/file.txt")
    fs.remove(vp)
    mock_sftp.remove.assert_called_once_with(b"/home/user/file.txt")


def test_rename_calls_sftp_rename() -> None:
    fs, _, mock_sftp = _make_fs()
    src = fs.path("/home/user/old.txt")
    dst = fs.path("/home/user/new.txt")
    fs.rename(src, dst)
    mock_sftp.rename.assert_called_once_with(b"/home/user/old.txt", b"/home/user/new.txt")


def test_rmdir_calls_sftp_rmdir() -> None:
    fs, _, mock_sftp = _make_fs()
    vp = fs.path("/home/user/emptydir")
    fs.rmdir(vp)
    mock_sftp.rmdir.assert_called_once_with(b"/home/user/emptydir")


def test_mkdir_calls_sftp_mkdir() -> None:
    fs, _, mock_sftp = _make_fs()
    vp = fs.path("/home/user/newdir")
    fs.mkdir(vp)
    mock_sftp.mkdir.assert_called_once_with(b"/home/user/newdir")


# ── copy_stat ─────────────────────────────────────────────────────────────────


def test_copy_stat_sets_mtime_and_mode() -> None:
    fs, _, mock_sftp = _make_fs()
    vp = fs.path("/home/user/file.txt")
    fs.copy_stat(vp, Stat(modified=5000.0, mode=0o644))
    mock_sftp.utime.assert_called_once_with(b"/home/user/file.txt", (5000.0, 5000.0))
    mock_sftp.chmod.assert_called_once_with(b"/home/user/file.txt", 0o644)


def test_copy_stat_skips_negative_values() -> None:
    fs, _, mock_sftp = _make_fs()
    vp = fs.path("/home/user/file.txt")
    fs.copy_stat(vp, Stat(modified=-1.0, mode=-1))
    mock_sftp.utime.assert_not_called()
    mock_sftp.chmod.assert_not_called()


# ── readlink ──────────────────────────────────────────────────────────────────


def test_readlink_raises_oserror_when_not_a_link() -> None:
    fs, _, mock_sftp = _make_fs()
    mock_sftp.readlink.return_value = None
    vp = fs.path("/home/user/file.txt")
    with pytest.raises(OSError, match="not a symbolic link"):
        fs.readlink(vp)


# ── dict cache ────────────────────────────────────────────────────────────────


def test_refresh_path_evicts_both_follow_symlink_variants() -> None:
    fs, mock_ssh, _ = _make_fs()
    output = _stat_record("f.txt")
    _set_exec_output(mock_ssh, output)
    # warm both cache keys
    fs._dir_stat("/home/user", follow_symlinks=False)
    fs._dir_stat("/home/user", follow_symlinks=True)
    assert mock_ssh.exec_command.call_count == 2
    # evict
    fs.refresh(fs.path("/home/user"))
    # both keys must have been removed
    assert ("/home/user", False) not in fs._stat_cache
    assert ("/home/user", True) not in fs._stat_cache


def test_refresh_none_clears_all_cache_entries() -> None:
    fs, mock_ssh, _ = _make_fs()
    _set_exec_output(mock_ssh, _stat_record("f.txt"))
    fs._dir_stat("/home/user", follow_symlinks=False)
    fs._dir_stat("/var/log", follow_symlinks=False)
    assert len(fs._stat_cache) == 2
    fs.refresh()
    assert len(fs._stat_cache) == 0


# ── _PipelinedWriter ──────────────────────────────────────────────────────────


def test_write_returns_pipelined_writer() -> None:
    fs, _, mock_sftp = _make_fs()
    mock_file = MagicMock()
    mock_sftp.open.return_value = mock_file
    writer = fs.write(fs.path("/home/user/out.bin"))
    mock_file.set_pipelined.assert_called_once_with(True)
    writer.write(b"hello")
    mock_file.write.assert_called_once_with(b"hello")


def test_write_close_evicts_parent_cache() -> None:
    fs, mock_ssh, mock_sftp = _make_fs()
    # warm cache for /home/user
    _set_exec_output(mock_ssh, _stat_record("out.bin"))
    fs._dir_stat("/home/user", follow_symlinks=False)
    assert ("/home/user", False) in fs._stat_cache
    # write and close
    mock_sftp.open.return_value = MagicMock()
    writer = fs.write(fs.path("/home/user/out.bin"))
    writer.close()
    assert ("/home/user", False) not in fs._stat_cache


# ── post-mutation eviction ────────────────────────────────────────────────────


def test_remove_evicts_parent_cache() -> None:
    fs, mock_ssh, _ = _make_fs()
    _set_exec_output(mock_ssh, _stat_record("file.txt"))
    fs._dir_stat("/home/user", follow_symlinks=False)
    fs.remove(fs.path("/home/user/file.txt"))
    assert ("/home/user", False) not in fs._stat_cache


def test_rename_evicts_both_parent_caches() -> None:
    fs, mock_ssh, _ = _make_fs()
    _set_exec_output(mock_ssh, _stat_record("old.txt"))
    fs._dir_stat("/home/user", follow_symlinks=False)
    fs._dir_stat("/var/log", follow_symlinks=False)
    fs.rename(fs.path("/home/user/old.txt"), fs.path("/var/log/new.txt"))
    assert ("/home/user", False) not in fs._stat_cache
    assert ("/var/log", False) not in fs._stat_cache


def test_mkdir_evicts_parent_cache() -> None:
    fs, mock_ssh, _ = _make_fs()
    _set_exec_output(mock_ssh, _stat_record("subdir", ftype="directory"))
    fs._dir_stat("/home/user", follow_symlinks=False)
    fs.mkdir(fs.path("/home/user/newdir"))
    assert ("/home/user", False) not in fs._stat_cache


def test_rmdir_evicts_parent_cache() -> None:
    fs, mock_ssh, _ = _make_fs()
    _set_exec_output(mock_ssh, _stat_record("emptydir", ftype="directory"))
    fs._dir_stat("/home/user", follow_symlinks=False)
    fs.rmdir(fs.path("/home/user/emptydir"))
    assert ("/home/user", False) not in fs._stat_cache
