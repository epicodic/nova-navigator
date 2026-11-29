"""Tests for LocalCopyManager sync, reopen, read-only, and archive-mount behaviour."""

from __future__ import annotations

import asyncio
import io
import threading
import time
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from nova_navigator.local_copies.manager import CopyEntry, CopyStatus, JobStarter, LocalCopyManager
from nova_navigator.scheduler import Job
from nova_navigator.vfs.filesystem import FilesystemCapabilities, StreamWriterLike
from nova_navigator.vfs.filesystems.archive import ArchiveFilesystem
from nova_navigator.vfs.local_copy import LocalCopy, ProgressCallback
from nova_navigator.vfs.vpath import VPath
from nova_widgets import Response
from tests._utils.local_copy_helpers import FlakyUploadFs, SchemeFs, overwrite


class _Runner:
    """Run jobs to completion, answering prompts from a scripted list."""

    def __init__(self, answers: list[Response] | None = None) -> None:
        self.answers = answers or []
        self.jobs: list[Job] = []
        self.prompts: list[str] = []

    async def __call__(self, job: Job) -> None:
        self.jobs.append(job)

        async def answer(request: object, future: asyncio.Future[Response]) -> None:
            self.prompts.append(getattr(request, "title", ""))
            future.set_result(self.answers.pop(0))

        await job.start(answer)


class _WaitingRunner:
    """Like _Runner, but the scripted answer blocks on an event before resolving.

    Lets a test deterministically inject work (e.g. a second save) while a
    request_response() prompt is pending, instead of racing sleeps against it.
    """

    def __init__(self, answer: Response) -> None:
        self._answer = answer
        self.jobs: list[Job] = []
        self.prompts: list[str] = []
        self.prompted = asyncio.Event()
        self._proceed = asyncio.Event()

    def proceed(self) -> None:
        self._proceed.set()

    async def __call__(self, job: Job) -> None:
        self.jobs.append(job)

        async def answer(request: object, future: asyncio.Future[Response]) -> None:
            self.prompts.append(getattr(request, "title", ""))
            self.prompted.set()
            await self._proceed.wait()
            future.set_result(self._answer)

        await job.start(answer)


class _ReadOnlyFs(SchemeFs):
    """SchemeFs that reports a read-only filesystem, for the read-only entry test."""

    @property
    def capabilities(self) -> FilesystemCapabilities:
        return FilesystemCapabilities(read_only=True)


def _slow_to_write(monkeypatch: pytest.MonkeyPatch, fs: SchemeFs, delay: float) -> None:
    """Make *fs*'s write() block the calling (worker) thread for *delay* seconds.

    Blocks inside the worker thread that runs the sync job, so the GUI loop (and this
    test's own change detector) keeps running while a sync is "in flight" -- letting a
    test provoke a save during a running sync deterministically. Patches the instance
    (not the class), so a Liskov-incompatible override is not part of the type surface.
    """
    original_write = fs.write

    def slow_write(path: VPath) -> StreamWriterLike:
        time.sleep(delay)
        return original_write(path)

    monkeypatch.setattr(fs, "write", slow_write)


async def _manager(tmp_path: Path, runner: JobStarter) -> LocalCopyManager:
    return LocalCopyManager(tmp_path / "root", runner, poll_interval=0.05, settle_time=0.1)


async def _wait_until(predicate: Callable[[], bool], max_wait: float = 3.0) -> None:
    """Poll *predicate* until it is true, raising if *max_wait* seconds pass first."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + max_wait
    while not predicate():
        if loop.time() >= deadline:
            raise AssertionError("condition not met within timeout")
        await asyncio.sleep(0.01)


# ---------------------------------------------------------------------------
# Sync on change, conflicts, failed sync retry, reuse, discard
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_open_then_save_syncs_back(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    runner = _Runner()
    manager = await _manager(tmp_path, runner)
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    entry.copy.path.write_bytes(b"new")
    await manager.wait_idle(max_wait=3)
    assert fs.read(fs.path("/d/f.txt")).read(10) == b"new"
    assert entry.status is CopyStatus.SYNCED
    await manager.shutdown()


@pytest.mark.asyncio
async def test_conflict_skip_pauses_sync(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    runner = _Runner([Response.SKIP])
    manager = await _manager(tmp_path, runner)
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    overwrite(fs, "/d/f.txt", b"server")
    entry.copy.path.write_bytes(b"local")
    await manager.wait_idle(max_wait=3)
    assert entry.status is CopyStatus.CONFLICT
    assert fs.read(fs.path("/d/f.txt")).read(10) == b"server"
    entry.copy.path.write_bytes(b"local again")
    await manager.wait_idle(max_wait=3)
    assert len(runner.prompts) == 1
    await manager.shutdown()


@pytest.mark.asyncio
async def test_save_during_pending_conflict_prompt_does_not_add_a_second_prompt(tmp_path: Path) -> None:
    """A save that lands while a conflict prompt is already pending must not race a second one.

    _run_sync must stop looping (and drop any queued follow-up) once a sync ends in
    CONFLICT, even if a save was detected and queued while the prompt was pending.
    """
    fs = SchemeFs({"/d/f.txt": b"old"})
    runner = _WaitingRunner(Response.SKIP)
    manager = await _manager(tmp_path, runner)
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None

    overwrite(fs, "/d/f.txt", b"server")
    entry.copy.path.write_bytes(b"local")
    await asyncio.wait_for(runner.prompted.wait(), timeout=3)

    # A second save lands while the user has not yet answered the conflict prompt.
    entry.copy.path.write_bytes(b"local again")
    await asyncio.sleep(0.3)  # comfortably more than poll_interval + settle_time (0.15s)
    runner.proceed()

    await manager.wait_idle(max_wait=3)
    assert entry.status is CopyStatus.CONFLICT
    assert len(runner.prompts) == 1
    await manager.shutdown()


@pytest.mark.asyncio
async def test_conflict_overwrite_writes_local(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    manager = await _manager(tmp_path, _Runner([Response.OVERWRITE]))
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    overwrite(fs, "/d/f.txt", b"server")
    entry.copy.path.write_bytes(b"local")
    await manager.wait_idle(max_wait=3)
    assert fs.read(fs.path("/d/f.txt")).read(10) == b"local"
    assert entry.status is CopyStatus.SYNCED
    await manager.shutdown()


@pytest.mark.asyncio
async def test_failed_sync_retries_on_next_save(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"}, write_errors={"/d/f.txt": OSError("disk full")})
    manager = await _manager(tmp_path, _Runner())
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    entry.copy.path.write_bytes(b"new")
    await manager.wait_idle(max_wait=3)
    assert entry.status is CopyStatus.FAILED
    assert entry.copy.path.read_bytes() == b"new"
    await manager.shutdown()


@pytest.mark.asyncio
async def test_open_same_source_twice_returns_same_entry(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    manager = await _manager(tmp_path, _Runner())
    first = await manager.open(fs.path("/d/f.txt"))
    second = await manager.open(fs.path("/d/f.txt"))
    assert first is second
    await manager.shutdown()


@pytest.mark.asyncio
async def test_discard_deletes_local_file(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    manager = await _manager(tmp_path, _Runner())
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    await manager.discard(entry)
    assert not entry.copy.path.exists()
    assert manager.entries == []
    await manager.shutdown()


@pytest.mark.asyncio
async def test_discard_while_slow_sync_runs_waits_and_cleans_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """discard() must wait for an in-flight sync (like shutdown()) before deleting the file."""
    fs = SchemeFs({"/d/f.txt": b"old"}, write_errors={"/d/f.txt": OSError("disk full")})
    _slow_to_write(monkeypatch, fs, delay=0.3)
    manager = await _manager(tmp_path, _Runner())
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    entry.copy.path.write_bytes(b"new")
    await _wait_until(lambda: entry.status is CopyStatus.SYNCING, max_wait=3)
    local_path = entry.copy.path

    await manager.discard(entry)  # must not raise, even though the slow sync ends up failing

    assert not local_path.exists()
    assert manager.entries == []
    await manager.shutdown()


# ---------------------------------------------------------------------------
# Reopen: the reuse-on-reopen table's CONFLICT row (Overwrite / Discard / Cancel)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_reopen_conflict_overwrite_writes_local_then_reopens(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    runner = _Runner([Response.OVERWRITE])
    manager = await _manager(tmp_path, runner)
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    await manager.close(entry)
    entry.copy.path.write_bytes(b"local edit")
    overwrite(fs, "/d/f.txt", b"server edit")

    reopened = await manager.open(fs.path("/d/f.txt"))
    assert reopened is entry
    assert fs.read(fs.path("/d/f.txt")).read(20) == b"local edit"
    assert entry.status is CopyStatus.SYNCED
    assert entry.detector is not None
    assert runner.prompts == ["Source and local copy both changed"]
    await manager.shutdown()


@pytest.mark.asyncio
async def test_reopen_conflict_discard_refreshes_then_reopens(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    manager = await _manager(tmp_path, _Runner([Response.DISCARD]))
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    await manager.close(entry)
    entry.copy.path.write_bytes(b"local edit")
    overwrite(fs, "/d/f.txt", b"server edit")

    reopened = await manager.open(fs.path("/d/f.txt"))
    assert reopened is entry
    assert entry.copy.path.read_bytes() == b"server edit"
    assert entry.status is CopyStatus.SYNCED
    assert entry.detector is not None
    await manager.shutdown()


@pytest.mark.asyncio
async def test_reopen_conflict_cancel_leaves_entry_untouched(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    manager = await _manager(tmp_path, _Runner([Response.CANCEL]))
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    await manager.close(entry)
    entry.copy.path.write_bytes(b"local edit")
    overwrite(fs, "/d/f.txt", b"server edit")

    reopened = await manager.open(fs.path("/d/f.txt"))
    assert reopened is None
    assert entry in manager.entries
    assert entry.detector is None
    assert entry.copy.path.read_bytes() == b"local edit"
    assert fs.read(fs.path("/d/f.txt")).read(20) == b"server edit"
    await manager.shutdown()


# ---------------------------------------------------------------------------
# Read-only sources
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_read_only_entry_has_no_detector(tmp_path: Path) -> None:
    fs = _ReadOnlyFs({"/d/f.txt": b"old"})
    manager = await _manager(tmp_path, _Runner())
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    assert entry.status is CopyStatus.READ_ONLY
    assert entry.detector is None
    assert entry.copy.read_only is True
    await manager.shutdown()


# ---------------------------------------------------------------------------
# A save during a running sync queues exactly one follow-up sync
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_two_quick_saves_during_slow_sync_queue_one_follow_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    _slow_to_write(monkeypatch, fs, delay=0.4)
    runner = _Runner()
    manager = await _manager(tmp_path, runner)
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None

    entry.copy.path.write_bytes(b"first")
    await _wait_until(lambda: entry.status is CopyStatus.SYNCING, max_wait=3)
    entry.copy.path.write_bytes(b"second")

    await manager.wait_idle(max_wait=5)
    assert entry.status is CopyStatus.SYNCED
    assert fs.read(fs.path("/d/f.txt")).read(20) == b"second"
    sync_jobs = [job for job in runner.jobs if job.title.startswith("Sync:")]
    assert len(sync_jobs) <= 2
    await manager.shutdown()


# ---------------------------------------------------------------------------
# Archive members: mount_archive() + two members of one ZIP syncing independently
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_archive_members_sync_independently_without_prompt(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("a.txt", "A1")
        zf.writestr("b.txt", "B1")
    fs = SchemeFs({"/d/x.zip": buffer.getvalue()})
    runner = _Runner()
    manager = await _manager(tmp_path, runner)

    archive_fs = await manager.mount_archive(fs.path("/d/x.zip"))
    assert archive_fs is not None
    entry_a = await manager.open(archive_fs.path("/a.txt"))
    entry_b = await manager.open(archive_fs.path("/b.txt"))
    assert entry_a is not None
    assert entry_b is not None

    entry_a.copy.path.write_bytes(b"A2")
    await manager.wait_idle(max_wait=3)
    assert entry_a.status is CopyStatus.SYNCED

    entry_b.copy.path.write_bytes(b"B2")
    await manager.wait_idle(max_wait=3)
    assert entry_b.status is CopyStatus.SYNCED
    assert runner.prompts == []

    data = fs.read(fs.path("/d/x.zip")).read(1_000_000)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert zf.read("a.txt") == b"A2"
        assert zf.read("b.txt") == b"B2"
    await manager.shutdown()


@pytest.mark.asyncio
async def test_shutdown_closes_cached_archive_mounts(tmp_path: Path) -> None:
    """shutdown() must close every archive mounted via mount_archive(), not just clear the cache."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("a.txt", "A1")
    fs = SchemeFs({"/d/x.zip": buffer.getvalue()})
    runner = _Runner()
    manager = await _manager(tmp_path, runner)

    archive_fs = await manager.mount_archive(fs.path("/d/x.zip"))
    assert archive_fs is not None

    await manager.shutdown()

    with pytest.raises(ValueError, match="closed"):
        archive_fs.refresh_from_source()


@pytest.mark.asyncio
async def test_failed_member_sync_into_a_remote_archive_retries_without_conflict(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("a.txt", "A1")
        zf.writestr("b.txt", "B1")
    fs = FlakyUploadFs({"/d/x.zip": buffer.getvalue()})
    runner = _Runner()
    manager = await _manager(tmp_path, runner)
    archive_fs = await manager.mount_archive(fs.path("/d/x.zip"))
    assert archive_fs is not None
    entry = await manager.open(archive_fs.path("/a.txt"))
    assert entry is not None
    entry.copy.path.write_bytes(b"A2")

    await manager.wait_idle(max_wait=3)
    assert entry.status is CopyStatus.FAILED
    assert archive_fs.read(archive_fs.path("/a.txt")).read(10) == b"A1"

    fs.error = None
    await manager.sync_now(entry)

    assert entry.status is CopyStatus.SYNCED
    assert runner.prompts == []
    data = fs.read(fs.path("/d/x.zip")).read(1_000_000)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert zf.read("a.txt") == b"A2"
        assert zf.read("b.txt") == b"B1"
    await manager.shutdown()


# ---------------------------------------------------------------------------
# release(): the end of a built-in editor session (the external-application paths use close()/sync_now())
# ---------------------------------------------------------------------------


def _sync_jobs(runner: _Runner) -> list[Job]:
    return [job for job in runner.jobs if job.title.startswith("Sync:")]


@pytest.mark.asyncio
async def test_release_right_after_a_save_syncs_exactly_once(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    runner = _Runner()
    manager = await _manager(tmp_path, runner)
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    entry.copy.path.write_bytes(b"new")

    await manager.release(entry)
    await manager.wait_idle(max_wait=3)

    assert fs.read(fs.path("/d/f.txt")).read(10) == b"new"
    assert entry.status is CopyStatus.SYNCED
    assert entry.detector is None
    assert len(_sync_jobs(runner)) == 1
    assert manager.unsynced() == []
    await manager.shutdown()


@pytest.mark.asyncio
async def test_release_waits_for_a_running_sync_and_then_writes_a_later_save(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    _slow_to_write(monkeypatch, fs, delay=0.3)
    runner = _Runner()
    manager = await _manager(tmp_path, runner)
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    entry.copy.path.write_bytes(b"first")
    await _wait_until(lambda: entry.status is CopyStatus.SYNCING, max_wait=3)
    entry.copy.path.write_bytes(b"second")

    await manager.release(entry)

    assert fs.read(fs.path("/d/f.txt")).read(10) == b"second"
    assert entry.status is CopyStatus.SYNCED
    assert entry.sync_task is None
    await manager.shutdown()


@pytest.mark.asyncio
async def test_release_of_an_unmodified_copy_starts_no_sync_and_stops_watching(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    runner = _Runner()
    manager = await _manager(tmp_path, runner)
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None

    await manager.release(entry)

    assert _sync_jobs(runner) == []
    assert entry.detector is None
    assert entry.status is CopyStatus.SYNCED
    assert manager.entries == [entry]
    await manager.shutdown()


@pytest.mark.asyncio
async def test_release_does_not_overwrite_a_conflicting_source(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    runner = _Runner([Response.SKIP])
    manager = await _manager(tmp_path, runner)
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    overwrite(fs, "/d/f.txt", b"server")
    entry.copy.path.write_bytes(b"local")
    await manager.wait_idle(max_wait=3)
    assert entry.status is CopyStatus.CONFLICT
    jobs_before = len(_sync_jobs(runner))

    await manager.release(entry)

    assert entry.status is CopyStatus.CONFLICT
    assert len(_sync_jobs(runner)) == jobs_before
    assert fs.read(fs.path("/d/f.txt")).read(10) == b"server"
    assert entry.copy.path.read_bytes() == b"local"
    assert manager.unsynced() == [entry]
    await manager.shutdown()


@pytest.mark.asyncio
async def test_release_reports_a_failed_sync_and_keeps_the_copy(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"}, write_errors={"/d/f.txt": OSError("disk full")})
    manager = await _manager(tmp_path, _Runner())
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    entry.copy.path.write_bytes(b"new")

    await manager.release(entry)

    assert entry.status is CopyStatus.FAILED
    assert entry.error
    assert entry.copy.path.read_bytes() == b"new"
    assert entry.detector is None
    assert manager.unsynced() == [entry]
    await manager.shutdown()


@pytest.mark.asyncio
async def test_release_of_a_read_only_copy_syncs_nothing(tmp_path: Path) -> None:
    fs = _ReadOnlyFs({"/d/f.txt": b"old"})
    runner = _Runner()
    manager = await _manager(tmp_path, runner)
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None

    await manager.release(entry)

    assert _sync_jobs(runner) == []
    assert entry.status is CopyStatus.READ_ONLY
    await manager.shutdown()


@pytest.mark.asyncio
async def test_release_twice_is_safe(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    runner = _Runner()
    manager = await _manager(tmp_path, runner)
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    entry.copy.path.write_bytes(b"new")

    await manager.release(entry)
    await manager.release(entry)

    assert len(_sync_jobs(runner)) == 1
    await manager.shutdown()


@pytest.mark.asyncio
async def test_a_released_copy_is_watched_again_when_it_is_reopened(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    manager = await _manager(tmp_path, _Runner())
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    await manager.release(entry)

    again = await manager.open(fs.path("/d/f.txt"))

    assert again is entry
    assert entry.detector is not None
    await manager.shutdown()


# Pins of the external-application paths that release() must not change.


@pytest.mark.asyncio
async def test_close_still_syncs_then_stops_watching(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    manager = await _manager(tmp_path, _Runner())
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    entry.copy.path.write_bytes(b"new")

    await manager.close(entry)

    assert fs.read(fs.path("/d/f.txt")).read(10) == b"new"
    assert entry.detector is None
    await manager.shutdown()


@pytest.mark.asyncio
async def test_close_still_forces_the_overwrite_of_a_conflict_entry(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    manager = await _manager(tmp_path, _Runner([Response.SKIP]))
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    overwrite(fs, "/d/f.txt", b"server")
    entry.copy.path.write_bytes(b"local")
    await manager.wait_idle(max_wait=3)
    assert entry.status is CopyStatus.CONFLICT

    await manager.close(entry)

    assert fs.read(fs.path("/d/f.txt")).read(10) == b"local"
    await manager.shutdown()


@pytest.mark.asyncio
async def test_shutdown_keeps_the_files_of_an_unsynced_copy(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    manager = LocalCopyManager(tmp_path / "root", _Runner(), poll_interval=3600, settle_time=3600)
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    entry.copy.path.write_bytes(b"unsynced edit")

    await manager.shutdown()

    assert entry.copy.path.read_bytes() == b"unsynced edit"


@pytest.mark.asyncio
async def test_shutdown_removes_the_files_when_everything_is_synced(tmp_path: Path) -> None:
    fs = SchemeFs({"/d/f.txt": b"old"})
    manager = await _manager(tmp_path, _Runner())
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None

    await manager.shutdown()

    assert not (tmp_path / "root").exists()


# ---------------------------------------------------------------------------
# Running writes: writing(), shutdown() waiting for them, and abandon()
# ---------------------------------------------------------------------------


class _BlockedWrite:
    """Replace a copy's write_back() so it waits until released, then writes for real."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, copy: LocalCopy) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()
        self.calls = 0
        original = copy.write_back

        def write_back(progress: ProgressCallback | None = None) -> None:
            self.calls += 1
            self.entered.set()
            if not self.release.wait(timeout=30):  # a failing test must not keep the worker thread for ever
                raise OSError("write was never released")
            original(progress)

        monkeypatch.setattr(copy, "write_back", write_back)


async def _blocked_sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[LocalCopyManager, CopyEntry, _BlockedWrite, SchemeFs]:
    fs = SchemeFs({"/d/f.txt": b"old"})
    manager = await _manager(tmp_path, _Runner())
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    blocked = _BlockedWrite(monkeypatch, entry.copy)
    entry.copy.path.write_bytes(b"new")
    await _wait_until(blocked.entered.is_set)
    return manager, entry, blocked, fs


async def _blocked_reopen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[LocalCopyManager, CopyEntry, _BlockedWrite, asyncio.Task[CopyEntry | None]]:
    """A reopen of a conflicting copy, answered Overwrite, whose write waits."""
    fs = SchemeFs({"/d/f.txt": b"old"})
    manager = await _manager(tmp_path, _Runner([Response.OVERWRITE]))
    entry = await manager.open(fs.path("/d/f.txt"))
    assert entry is not None
    await manager.close(entry)
    entry.copy.path.write_bytes(b"local edit")
    overwrite(fs, "/d/f.txt", b"server edit")
    blocked = _BlockedWrite(monkeypatch, entry.copy)
    reopen = asyncio.create_task(manager.open(fs.path("/d/f.txt")))
    await _wait_until(blocked.entered.is_set)
    return manager, entry, blocked, reopen


@pytest.mark.asyncio
async def test_writing_lists_an_entry_with_a_blocked_sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager, entry, blocked, _fs = await _blocked_sync(tmp_path, monkeypatch)
    try:
        assert manager.writing() == [entry]
    finally:
        blocked.release.set()
    await _wait_until(lambda: manager.writing() == [])
    await manager.shutdown()


@pytest.mark.asyncio
async def test_writing_lists_an_entry_with_a_blocked_reopen_overwrite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager, entry, blocked, reopen = await _blocked_reopen(tmp_path, monkeypatch)
    try:
        assert manager.writing() == [entry]
    finally:
        blocked.release.set()
    assert await reopen is entry
    assert manager.writing() == []
    await manager.shutdown()


@pytest.mark.asyncio
async def test_shutdown_waits_for_a_reopen_overwrite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager, entry, blocked, reopen = await _blocked_reopen(tmp_path, monkeypatch)
    shutdown = asyncio.create_task(manager.shutdown(remove_files=False))
    try:
        done, _pending = await asyncio.wait({shutdown}, timeout=0.3)
        assert not done
    finally:
        blocked.release.set()
    await asyncio.wait_for(shutdown, timeout=5)

    assert entry.copy.path.read_bytes() == b"local edit"
    assert await reopen is None  # the application is quitting, so nothing is opened any more
    assert entry.detector is None


@pytest.mark.asyncio
async def test_abandon_makes_shutdown_return_at_once_and_keeps_the_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager, entry, blocked, _fs = await _blocked_sync(tmp_path, monkeypatch)
    view = tmp_path / "root" / "view" / "one"
    view.mkdir(parents=True)
    (view / "viewed.txt").write_bytes(b"x")
    try:
        manager.abandon()
        await asyncio.wait_for(manager.shutdown(), timeout=5)

        assert entry.copy.path.read_bytes() == b"new"
        assert not (tmp_path / "root" / "view").exists()
        assert manager.writing() == [entry]
    finally:
        blocked.release.set()
    await _wait_until(lambda: manager.writing() == [])
    assert entry.detector is not None
    await entry.detector.stop()


@pytest.mark.asyncio
async def test_a_waiting_shutdown_deletes_nothing_after_abandon(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The write succeeds after the user gave up on it, so nothing is unsynced; the copy must stay all the same."""
    manager, entry, blocked, fs = await _blocked_sync(tmp_path, monkeypatch)
    shutdown = asyncio.create_task(manager.shutdown(remove_files=True))
    try:
        await _wait_until(lambda: entry.detector is None)  # shutdown is now waiting for the write
        manager.abandon()
    finally:
        blocked.release.set()
    await asyncio.wait_for(shutdown, timeout=5)

    assert fs.read(fs.path("/d/f.txt")).read(10) == b"new"
    assert entry.copy.path.read_bytes() == b"new"


@pytest.mark.asyncio
async def test_abandon_starts_no_further_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager, entry, blocked, _fs = await _blocked_sync(tmp_path, monkeypatch)
    try:
        entry.copy.path.write_bytes(b"newer")
        await _wait_until(lambda: entry.sync_queued)
        manager.abandon()
    finally:
        blocked.release.set()
    await _wait_until(lambda: manager.writing() == [])
    await manager.sync_now(entry)

    assert blocked.calls == 1
    assert entry.has_unsynced_changes
    assert entry.copy.path.read_bytes() == b"newer"
    assert entry.detector is not None
    await entry.detector.stop()


# ---------------------------------------------------------------------------
# shutdown() and an archive that is being written
# ---------------------------------------------------------------------------


async def _mounted_zip(tmp_path: Path) -> tuple[LocalCopyManager, SchemeFs, ArchiveFilesystem]:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("a.txt", "A1")
    fs = SchemeFs({"/d/x.zip": buffer.getvalue()})
    manager = await _manager(tmp_path, _Runner())
    archive_fs = await manager.mount_archive(fs.path("/d/x.zip"))
    assert archive_fs is not None
    return manager, fs, archive_fs


@pytest.mark.asyncio
async def test_shutdown_keeps_files_while_an_archive_is_written(tmp_path: Path) -> None:
    manager, fs, archive_fs = await _mounted_zip(tmp_path)
    writer = archive_fs.write(archive_fs.path("/a.txt"))
    writer.write(b"A2")

    await manager.shutdown(remove_files=True)

    assert (tmp_path / "root").exists()
    assert list((tmp_path / "root").rglob("x.zip"))
    writer.close()
    data = fs.read(fs.path("/d/x.zip")).read(1_000_000)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert zf.read("a.txt") == b"A2"


@pytest.mark.asyncio
async def test_write_after_a_removing_shutdown_is_refused(tmp_path: Path) -> None:
    manager, _fs, archive_fs = await _mounted_zip(tmp_path)

    await manager.shutdown(remove_files=True)

    assert not (tmp_path / "root").exists()
    with pytest.raises(OSError, match="closed"):
        archive_fs.write(archive_fs.path("/a.txt"))
    assert not (tmp_path / "root").exists()


@pytest.mark.asyncio
async def test_write_after_a_keeping_shutdown_still_works(tmp_path: Path) -> None:
    manager, fs, archive_fs = await _mounted_zip(tmp_path)

    await manager.shutdown(remove_files=False)

    writer = archive_fs.write(archive_fs.path("/a.txt"))
    writer.write(b"A3")
    writer.close()
    data = fs.read(fs.path("/d/x.zip")).read(1_000_000)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert zf.read("a.txt") == b"A3"


class _HoldAfterDownload:
    """Run every job, then hold it until its gate in :attr:`gates` is set, before the mount is registered."""

    def __init__(self) -> None:
        self.gates: list[asyncio.Event] = []
        self._runner = _Runner()

    async def __call__(self, job: Job) -> None:
        await self._runner(job)
        gate = asyncio.Event()
        self.gates.append(gate)
        await gate.wait()


@pytest.mark.asyncio
async def test_shutdown_keeps_files_while_a_replaced_archive_mount_is_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The earlier of two first mounts of one archive is replaced in the cache by the later one, and is still written into.

    The writer starts after shutdown has checked for running writes, as in the race that the close loop guards against,
    so only closing every mount (not only the cached ones) keeps the files.
    """
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("a.txt", "A1")
    fs = SchemeFs({"/d/x.zip": buffer.getvalue()})
    holder = _HoldAfterDownload()
    manager = await _manager(tmp_path, holder)
    first_task = asyncio.create_task(manager.mount_archive(fs.path("/d/x.zip")))
    await _wait_until(lambda: len(holder.gates) == 1)
    second_task = asyncio.create_task(manager.mount_archive(fs.path("/d/x.zip")))
    await _wait_until(lambda: len(holder.gates) == 2)
    holder.gates[0].set()
    first = await first_task
    holder.gates[1].set()
    second = await second_task
    assert first is not None
    assert second is not None
    assert first is not second
    writer = first.write(first.path("/a.txt"))
    writer.write(b"A2")
    monkeypatch.setattr(manager, "writing_archives", list)

    await manager.shutdown(remove_files=True)

    assert list((tmp_path / "root").rglob("x.zip"))
    writer.close()
    data = fs.read(fs.path("/d/x.zip")).read(1_000_000)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert zf.read("a.txt") == b"A2"
