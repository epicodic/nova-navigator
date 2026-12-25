"""Integration tests for File > New > File action."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from nova_navigator.vfs.filesystems.local import LocalFilesystem
from nova_navigator.vfs.types import Stat
from nova_navigator.vfs.vpath import VPath
from nova_widgets import Response
from tests.integration.conftest import AppCtx, set_panels

_INPUT_NAME_DIALOG_PATH = "nova_navigator.nova_navigator.InputNameDialog"


def _auto_confirm_name_dialog(name: str) -> MagicMock:
    dialog = MagicMock()
    dialog.run = AsyncMock(return_value=Response.OK)
    dialog.value = name
    return dialog


def _auto_cancel_name_dialog() -> MagicMock:
    dialog = MagicMock()
    dialog.run = AsyncMock(return_value=Response.CANCEL)
    dialog.value = ""
    return dialog


@pytest.mark.asyncio
@pytest.mark.integration
async def test_new_file_creates_empty_file_on_confirm(app_ctx: AppCtx) -> None:
    """New > File creates an empty file in the active panel's current path."""
    (app_ctx.src_dir / "existing.txt").write_text("")
    await set_panels(app_ctx)

    with patch(_INPUT_NAME_DIALOG_PATH, return_value=_auto_confirm_name_dialog("newfile.txt")):
        await app_ctx.pilot.app.run_action("new_file", app_ctx.screen)
        await app_ctx.pilot.pause()

    assert (app_ctx.src_dir / "newfile.txt").exists()
    assert (app_ctx.src_dir / "newfile.txt").read_bytes() == b""


@pytest.mark.asyncio
@pytest.mark.integration
async def test_new_file_does_nothing_on_cancel(app_ctx: AppCtx) -> None:
    """Cancelling the dialog creates nothing."""
    await set_panels(app_ctx)

    with patch(_INPUT_NAME_DIALOG_PATH, return_value=_auto_cancel_name_dialog()):
        await app_ctx.pilot.app.run_action("new_file", app_ctx.screen)
        await app_ctx.pilot.pause()

    assert not any(app_ctx.src_dir.iterdir())


@pytest.mark.asyncio
@pytest.mark.integration
async def test_new_file_shows_error_on_oserror(app_ctx: AppCtx) -> None:
    """An OSError from write shows an error notification."""
    (app_ctx.src_dir / "existing.txt").write_text("")
    await set_panels(app_ctx)

    with (
        patch(_INPUT_NAME_DIALOG_PATH, return_value=_auto_confirm_name_dialog("denied.txt")),
        patch.object(app_ctx.screen, "notify") as mock_notify,
        patch(
            "nova_navigator.vfs.filesystems.local.LocalFilesystem.write",
            side_effect=PermissionError(13, "Permission denied"),
        ),
    ):
        await app_ctx.pilot.app.run_action("new_file", app_ctx.screen)
        await app_ctx.pilot.pause()

    mock_notify.assert_called_once()
    assert mock_notify.call_args.kwargs["severity"] == "error"


def _notify_once_as_error(mock_notify: MagicMock) -> None:
    mock_notify.assert_called_once()
    assert mock_notify.call_args.kwargs["severity"] == "error"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_new_file_keeps_an_existing_file(app_ctx: AppCtx) -> None:
    """A name that is already a file is refused: its content is kept and one error is shown."""
    (app_ctx.src_dir / "existing.txt").write_bytes(b"keep me")
    await set_panels(app_ctx)

    with (
        patch(_INPUT_NAME_DIALOG_PATH, return_value=_auto_confirm_name_dialog("existing.txt")),
        patch.object(app_ctx.screen, "notify") as mock_notify,
    ):
        await app_ctx.pilot.app.run_action("new_file", app_ctx.screen)
        await app_ctx.pilot.pause()

    assert (app_ctx.src_dir / "existing.txt").read_bytes() == b"keep me"
    _notify_once_as_error(mock_notify)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_new_file_keeps_a_link_to_a_file(app_ctx: AppCtx) -> None:
    """A name that is a link to an existing file is refused: the link and its target stay as they were."""
    target = app_ctx.src_dir / "target.txt"
    target.write_bytes(b"target content")
    (app_ctx.src_dir / "link.txt").symlink_to(target)
    await set_panels(app_ctx)

    with (
        patch(_INPUT_NAME_DIALOG_PATH, return_value=_auto_confirm_name_dialog("link.txt")),
        patch.object(app_ctx.screen, "notify") as mock_notify,
    ):
        await app_ctx.pilot.app.run_action("new_file", app_ctx.screen)
        await app_ctx.pilot.pause()

    assert (app_ctx.src_dir / "link.txt").is_symlink()
    assert target.read_bytes() == b"target content"
    _notify_once_as_error(mock_notify)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_new_file_reports_an_existing_folder(app_ctx: AppCtx) -> None:
    """A name that is an existing folder is refused and the folder stays."""
    (app_ctx.src_dir / "folder").mkdir()
    await set_panels(app_ctx)

    with (
        patch(_INPUT_NAME_DIALOG_PATH, return_value=_auto_confirm_name_dialog("folder")),
        patch.object(app_ctx.screen, "notify") as mock_notify,
    ):
        await app_ctx.pilot.app.run_action("new_file", app_ctx.screen)
        await app_ctx.pilot.pause()

    assert (app_ctx.src_dir / "folder").is_dir()
    _notify_once_as_error(mock_notify)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_new_file_on_a_broken_link_creates_the_target(app_ctx: AppCtx) -> None:
    """A name that is a dangling link is not an existing name: the target is created, as before."""
    (app_ctx.src_dir / "dangling.txt").symlink_to(app_ctx.src_dir / "missing.txt")
    await set_panels(app_ctx)

    with patch(_INPUT_NAME_DIALOG_PATH, return_value=_auto_confirm_name_dialog("dangling.txt")):
        await app_ctx.pilot.app.run_action("new_file", app_ctx.screen)
        await app_ctx.pilot.pause()

    assert (app_ctx.src_dir / "missing.txt").read_bytes() == b""


@pytest.mark.asyncio
@pytest.mark.integration
async def test_new_file_does_not_write_when_the_existence_check_fails(app_ctx: AppCtx) -> None:
    """An error other than not-found from the existence check stops New File before any write."""
    await set_panels(app_ctx)

    original_stat = LocalFilesystem.stat_uncached

    def failing_stat(self: LocalFilesystem, path: VPath) -> Stat:
        if path.path.name == "check.txt":
            raise PermissionError(13, "Permission denied")
        return original_stat(self, path)

    with (
        patch(_INPUT_NAME_DIALOG_PATH, return_value=_auto_confirm_name_dialog("check.txt")),
        patch.object(app_ctx.screen, "notify") as mock_notify,
        patch.object(LocalFilesystem, "stat_uncached", new=failing_stat),
        patch.object(LocalFilesystem, "write") as mock_write,
    ):
        await app_ctx.pilot.app.run_action("new_file", app_ctx.screen)
        await app_ctx.pilot.pause()

    mock_write.assert_not_called()
    assert not (app_ctx.src_dir / "check.txt").exists()
    _notify_once_as_error(mock_notify)
