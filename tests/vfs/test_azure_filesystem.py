"""Tests for AzureFilesystem using an injected mock ContainerClient."""

from __future__ import annotations

import errno
from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError, ServiceRequestError
from azure.storage.blob import BlobPrefix, BlobProperties, ContainerClient

from nova_navigator.vfs.filesystem import finish_writer
from nova_navigator.vfs.filesystems.azure import AzureFilesystem


def _make_fs() -> tuple[AzureFilesystem, MagicMock]:
    """Return (fs, mock_client) with no real network activity."""
    mock_client = MagicMock(spec=ContainerClient)
    fs = AzureFilesystem("https://test.blob.core.windows.net", "testcontainer", client=mock_client)
    return fs, mock_client


def test_cwd_returns_root() -> None:
    fs, _ = _make_fs()
    assert str(fs.cwd().path) == "/"


def test_parent_returns_parent_directory() -> None:
    fs, _ = _make_fs()
    p = fs.path("/foo/bar/baz.txt")
    assert str(fs.parent(p).path) == "/foo/bar"


def test_parent_of_root_is_root() -> None:
    fs, _ = _make_fs()
    p = fs.path("/")
    assert str(fs.parent(p).path) == "/"


def test_is_same_device_always_true() -> None:
    fs, _ = _make_fs()
    p1 = fs.path("/a")
    p2 = fs.path("/b")
    assert fs.is_same_device(p1, p2) is True


def _make_blob_properties(name: str, size: int = 100, mtime: float = 1000.0) -> MagicMock:
    """Build a minimal BlobProperties-like mock."""
    props = MagicMock(spec=BlobProperties)
    props.name = name
    props.size = size
    props.last_modified = datetime.fromtimestamp(mtime, tz=UTC)
    return props


def _make_blob_prefix(name: str) -> MagicMock:
    """Build a BlobPrefix-like mock with a .name attribute."""
    prefix = MagicMock(spec=BlobPrefix)
    prefix.name = name
    return prefix


# ── iterdir ───────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_iterdir_root_passes_none_prefix() -> None:
    fs, mock_client = _make_fs()
    mock_client.walk_blobs.return_value = []
    async for _ in fs.iterdir(fs.path("/")):
        pass
    mock_client.walk_blobs.assert_called_once_with(name_starts_with=None, delimiter="/")


@pytest.mark.asyncio
async def test_iterdir_subdir_passes_prefix_with_slash() -> None:
    fs, mock_client = _make_fs()
    mock_client.walk_blobs.return_value = []
    async for _ in fs.iterdir(fs.path("/foo")):
        pass
    mock_client.walk_blobs.assert_called_once_with(name_starts_with="foo/", delimiter="/")


@pytest.mark.asyncio
async def test_iterdir_returns_blobs_and_prefixes() -> None:
    fs, mock_client = _make_fs()
    blob = _make_blob_properties("docs/readme.txt")
    prefix = _make_blob_prefix("docs/images/")
    mock_client.walk_blobs.return_value = [blob, prefix]
    paths = [str(p.path) async for p in fs.iterdir(fs.path("/docs"))]
    assert "/docs/readme.txt" in paths
    assert "/docs/images" in paths


@pytest.mark.asyncio
async def test_iterdir_skips_blob_whose_name_equals_prefix() -> None:
    """A blob whose name is exactly the directory prefix (e.g. 'foo/') is skipped."""
    fs, mock_client = _make_fs()
    # Blob named exactly "foo/" (the prefix itself) should be skipped
    dir_marker = _make_blob_properties("foo/")
    blob = _make_blob_properties("foo/bar.txt")
    mock_client.walk_blobs.return_value = [dir_marker, blob]
    paths = [str(p.path) async for p in fs.iterdir(fs.path("/foo"))]
    assert "/foo/bar.txt" in paths
    assert "/foo/" not in paths  # the prefix-named blob is skipped


@pytest.mark.asyncio
async def test_iterdir_keep_marker_blob_appears_in_listing() -> None:
    """The .keep marker blob is a regular blob and appears in iterdir results."""
    fs, mock_client = _make_fs()
    keep = _make_blob_properties("foo/.keep")
    blob = _make_blob_properties("foo/bar.txt")
    mock_client.walk_blobs.return_value = [keep, blob]
    paths = [str(p.path) async for p in fs.iterdir(fs.path("/foo"))]
    assert "/foo/.keep" in paths
    assert "/foo/bar.txt" in paths


# ── stat ──────────────────────────────────────────────────────────────────────


def test_stat_root_is_directory() -> None:
    fs, _ = _make_fs()
    s = fs.stat(fs.path("/"))
    assert s.is_directory is True
    assert s.size == 0


def test_stat_blob_returns_size_and_mtime() -> None:
    fs, mock_client = _make_fs()
    props = _make_blob_properties("data/file.txt", size=42, mtime=1234.0)
    mock_client.get_blob_client.return_value.get_blob_properties.return_value = props
    s = fs.stat(fs.path("/data/file.txt"))
    assert s.size == 42
    assert s.modified == pytest.approx(1234.0)
    assert s.is_directory is False


def test_stat_virtual_dir_synthesised_when_blobs_exist() -> None:
    fs, mock_client = _make_fs()
    mock_client.get_blob_client.return_value.get_blob_properties.side_effect = ResourceNotFoundError
    mock_client.list_blobs.return_value = [_make_blob_properties("folder/file.txt")]
    s = fs.stat(fs.path("/folder"))
    assert s.is_directory is True


def test_stat_missing_blob_raises_file_not_found() -> None:
    fs, mock_client = _make_fs()
    mock_client.get_blob_client.return_value.get_blob_properties.side_effect = ResourceNotFoundError
    mock_client.list_blobs.return_value = []
    with pytest.raises(FileNotFoundError):
        fs.stat(fs.path("/missing.txt"))


# ── read ──────────────────────────────────────────────────────────────────────


def test_read_returns_stream_reader() -> None:
    fs, mock_client = _make_fs()
    downloader = MagicMock()
    downloader.read.return_value = b"data"
    mock_client.get_blob_client.return_value.download_blob.return_value = downloader
    result = fs.read(fs.path("/file.txt"))
    assert result.read(4) == b"data"
    result.close()  # must not raise


def test_read_missing_raises_file_not_found() -> None:
    fs, mock_client = _make_fs()
    mock_client.get_blob_client.return_value.download_blob.side_effect = ResourceNotFoundError
    with pytest.raises(FileNotFoundError):
        fs.read(fs.path("/missing.txt"))


# ── write ─────────────────────────────────────────────────────────────────────


def test_write_uploads_on_close() -> None:
    fs, mock_client = _make_fs()
    writer = fs.write(fs.path("/out/file.txt"))
    writer.write(b"hello")
    writer.close()
    mock_client.get_blob_client.assert_called_with("out/file.txt")
    upload_call = mock_client.get_blob_client.return_value.upload_blob
    upload_call.assert_called_once()
    uploaded_buf = upload_call.call_args.args[0]
    assert uploaded_buf.read() == b"hello"
    _, kwargs = upload_call.call_args
    assert kwargs.get("overwrite") is True


# ── remove ────────────────────────────────────────────────────────────────────


def test_remove_calls_delete_blob() -> None:
    fs, mock_client = _make_fs()
    fs.remove(fs.path("/data/file.txt"))
    mock_client.get_blob_client.assert_called_with("data/file.txt")
    mock_client.get_blob_client.return_value.delete_blob.assert_called_once()


def test_remove_missing_raises_file_not_found() -> None:
    fs, mock_client = _make_fs()
    mock_client.get_blob_client.return_value.delete_blob.side_effect = ResourceNotFoundError
    with pytest.raises(FileNotFoundError):
        fs.remove(fs.path("/missing.txt"))


# ── rename ────────────────────────────────────────────────────────────────────


def test_rename_copies_then_deletes() -> None:
    fs, mock_client = _make_fs()
    src_blob_client = MagicMock()
    dst_blob_client = MagicMock()
    dst_blob_client.start_copy_from_url.return_value = {"copy_status": "success"}
    src_blob_client.url = "https://test.blob.core.windows.net/testcontainer/old.txt"

    def _get_client(name: str) -> MagicMock:
        return src_blob_client if name == "old.txt" else dst_blob_client

    mock_client.get_blob_client.side_effect = _get_client
    fs.rename(fs.path("/old.txt"), fs.path("/new.txt"))
    dst_blob_client.start_copy_from_url.assert_called_once_with(src_blob_client.url)
    src_blob_client.delete_blob.assert_called_once()


def test_rename_missing_raises_file_not_found() -> None:
    fs, mock_client = _make_fs()
    mock_client.get_blob_client.return_value.start_copy_from_url.side_effect = ResourceNotFoundError
    with pytest.raises(FileNotFoundError):
        fs.rename(fs.path("/missing.txt"), fs.path("/other.txt"))


# ── mkdir ─────────────────────────────────────────────────────────────────────


def test_mkdir_uploads_keep_marker() -> None:
    fs, mock_client = _make_fs()
    fs.mkdir(fs.path("/newdir"))
    mock_client.get_blob_client.assert_called_with("newdir/.keep")
    mock_client.get_blob_client.return_value.upload_blob.assert_called_once_with(b"", overwrite=False)


def test_mkdir_raises_if_exists() -> None:
    fs, mock_client = _make_fs()
    mock_client.get_blob_client.return_value.upload_blob.side_effect = ResourceExistsError
    with pytest.raises(FileExistsError):
        fs.mkdir(fs.path("/existing"))


# ── rmdir ─────────────────────────────────────────────────────────────────────


def test_rmdir_deletes_keep_marker() -> None:
    fs, mock_client = _make_fs()
    mock_client.list_blobs.return_value = []
    fs.rmdir(fs.path("/emptydir"))
    mock_client.get_blob_client.assert_called_with("emptydir/.keep")
    mock_client.get_blob_client.return_value.delete_blob.assert_called_once()


def test_rmdir_raises_enotempty_when_blobs_exist() -> None:
    fs, mock_client = _make_fs()
    extra = _make_blob_properties("mydir/extra.txt")
    mock_client.list_blobs.return_value = [extra]
    with pytest.raises(OSError, match="Directory not empty") as exc_info:
        fs.rmdir(fs.path("/mydir"))
    assert exc_info.value.errno == errno.ENOTEMPTY


def test_rmdir_raises_file_not_found_when_marker_absent() -> None:
    fs, mock_client = _make_fs()
    mock_client.list_blobs.return_value = []
    mock_client.get_blob_client.return_value.delete_blob.side_effect = ResourceNotFoundError
    with pytest.raises(FileNotFoundError):
        fs.rmdir(fs.path("/ghostdir"))


# ── readlink ──────────────────────────────────────────────────────────────────


def test_readlink_raises_einval() -> None:
    fs, _ = _make_fs()
    with pytest.raises(OSError, match="Not a symbolic link") as exc_info:
        fs.readlink(fs.path("/file.txt"))
    assert exc_info.value.errno == errno.EINVAL


# ── version_tag ───────────────────────────────────────────────────────────────


def test_version_tag_returns_blob_etag() -> None:
    fs, mock_client = _make_fs()
    props = MagicMock(spec=BlobProperties)
    props.etag = '"0x8D1234567890ABC"'
    mock_client.get_blob_client.return_value.get_blob_properties.return_value = props
    tag = fs.version_tag(fs.path("/data/file.txt"))
    mock_client.get_blob_client.assert_called_with("data/file.txt")
    assert tag == '"0x8D1234567890ABC"'


def test_version_tag_missing_blob_raises_file_not_found() -> None:
    fs, mock_client = _make_fs()
    mock_client.get_blob_client.return_value.get_blob_properties.side_effect = ResourceNotFoundError
    with pytest.raises(FileNotFoundError):
        fs.version_tag(fs.path("/missing.txt"))


# ── regressions A1-A3: directory rename, erase of directories, same device ────


def test_rename_moves_every_blob_under_a_directory() -> None:
    fs, mock_client = _make_fs()
    clients: dict[str, MagicMock] = {}

    def _get_client(name: str) -> MagicMock:
        if name not in clients:
            clients[name] = MagicMock(url=f"https://test.blob.core.windows.net/testcontainer/{name}")
            clients[name].start_copy_from_url.return_value = {"copy_status": "success"}
        return clients[name]

    mock_client.get_blob_client.side_effect = _get_client
    _get_client("dst").start_copy_from_url.side_effect = ResourceNotFoundError  # the copy finds no source blob
    names = ["src/.keep", "src/a.txt", "src/deep/b.txt"]
    mock_client.list_blobs.return_value = [_make_blob_properties(name) for name in names]

    fs.rename(fs.path("/src"), fs.path("/dst"))

    mock_client.list_blobs.assert_called_with(name_starts_with="src/")
    for name in names:
        moved = "dst/" + name.removeprefix("src/")
        _get_client(moved).start_copy_from_url.assert_called_once_with(_get_client(name).url)
        _get_client(name).delete_blob.assert_called_once()


def test_rmdir_after_removing_the_marker_succeeds() -> None:
    fs, mock_client = _make_fs()
    mock_client.list_blobs.return_value = []
    mock_client.get_blob_client.return_value.delete_blob.side_effect = [None, ResourceNotFoundError]
    fs.remove(fs.path("/d/.keep"))
    fs.rmdir(fs.path("/d"))


def test_rmdir_after_removing_the_last_blob_succeeds() -> None:
    fs, mock_client = _make_fs()
    mock_client.list_blobs.return_value = []
    mock_client.get_blob_client.return_value.delete_blob.side_effect = [None, ResourceNotFoundError]
    fs.remove(fs.path("/d/a.txt"))
    fs.rmdir(fs.path("/d"))


def test_second_rmdir_of_the_same_directory_raises_file_not_found() -> None:
    fs, mock_client = _make_fs()
    mock_client.list_blobs.return_value = []
    mock_client.get_blob_client.return_value.delete_blob.side_effect = [None, ResourceNotFoundError]
    fs.rmdir(fs.path("/d"))
    with pytest.raises(FileNotFoundError):
        fs.rmdir(fs.path("/d"))


def test_rmdir_of_parent_succeeds_after_its_emptied_subdirectory_is_removed() -> None:
    fs, mock_client = _make_fs()
    mock_client.list_blobs.return_value = []
    mock_client.get_blob_client.return_value.delete_blob.side_effect = [None, None, ResourceNotFoundError]
    fs.remove(fs.path("/p/d/a.txt"))
    fs.rmdir(fs.path("/p/d"))
    fs.rmdir(fs.path("/p"))


def test_is_same_device_is_false_for_another_container() -> None:
    fs, mock_client = _make_fs()
    other = AzureFilesystem("https://test.blob.core.windows.net", "othercontainer", client=mock_client)
    assert fs.is_same_device(fs.path("/a"), other.path("/a")) is False


def test_is_same_device_is_true_for_another_instance_of_the_same_container() -> None:
    fs, mock_client = _make_fs()
    again = AzureFilesystem("https://test.blob.core.windows.net/", "testcontainer", client=mock_client)
    assert fs.is_same_device(fs.path("/a"), again.path("/b")) is True


# ── regressions A4-A6: errors reach the caller, a failed move keeps the source ──


@pytest.mark.asyncio
async def test_iterdir_raises_the_listing_error() -> None:
    fs, mock_client = _make_fs()
    mock_client.walk_blobs.side_effect = ResourceNotFoundError
    with pytest.raises(FileNotFoundError):
        async for _ in fs.iterdir(fs.path("/")):
            pass


def test_stat_maps_connection_errors_to_oserror() -> None:
    fs, mock_client = _make_fs()
    mock_client.get_blob_client.return_value.get_blob_properties.side_effect = ServiceRequestError("no route to host")
    with pytest.raises(OSError, match="no route to host") as exc_info:
        fs.stat(fs.path("/file.txt"))
    assert exc_info.value.errno == errno.EIO


def test_write_maps_upload_errors_to_oserror() -> None:
    fs, mock_client = _make_fs()
    mock_client.get_blob_client.return_value.upload_blob.side_effect = ServiceRequestError("no route to host")
    writer = fs.write(fs.path("/out.txt"))
    writer.write(b"hello")
    with pytest.raises(OSError, match="no route to host") as exc_info:
        writer.close()
    assert exc_info.value.errno == errno.EIO


def _copy_properties(status: str) -> MagicMock:
    props = MagicMock()
    props.copy.status = status
    return props


def test_rename_keeps_the_source_when_the_copy_fails() -> None:
    fs, mock_client = _make_fs()
    src_blob_client = MagicMock()
    dst_blob_client = MagicMock()
    dst_blob_client.start_copy_from_url.return_value = {"copy_status": "failed"}

    def _get_client(name: str) -> MagicMock:
        return src_blob_client if name == "old.txt" else dst_blob_client

    mock_client.get_blob_client.side_effect = _get_client
    with pytest.raises(OSError, match="did not complete"):
        fs.rename(fs.path("/old.txt"), fs.path("/new.txt"))
    src_blob_client.delete_blob.assert_not_called()


def test_rename_waits_for_a_pending_copy() -> None:
    fs, mock_client = _make_fs()
    src_blob_client = MagicMock()
    dst_blob_client = MagicMock()
    dst_blob_client.start_copy_from_url.return_value = {"copy_status": "pending"}
    dst_blob_client.get_blob_properties.side_effect = [_copy_properties("pending"), _copy_properties("success")]

    def _get_client(name: str) -> MagicMock:
        return src_blob_client if name == "old.txt" else dst_blob_client

    mock_client.get_blob_client.side_effect = _get_client
    fs.rename(fs.path("/old.txt"), fs.path("/new.txt"))
    assert dst_blob_client.get_blob_properties.call_count == 2
    src_blob_client.delete_blob.assert_called_once()


# ── deleted during download, same-name rename, abandoned copy ─────────────────


def test_read_blob_deleted_during_download_raises_file_not_found() -> None:
    fs, mock_client = _make_fs()
    downloader = MagicMock()
    downloader.read.side_effect = ResourceNotFoundError
    mock_client.get_blob_client.return_value.download_blob.return_value = downloader
    reader = fs.read(fs.path("/file.txt"))
    with pytest.raises(FileNotFoundError):
        reader.read(4)


def test_rename_onto_itself_keeps_the_blob() -> None:
    fs, mock_client = _make_fs()
    blob_client = MagicMock()
    blob_client.start_copy_from_url.return_value = {"copy_status": "success"}
    mock_client.get_blob_client.return_value = blob_client
    fs.rename(fs.path("/same.txt"), fs.path("/same.txt"))
    blob_client.delete_blob.assert_not_called()


def test_rename_onto_itself_of_a_missing_blob_raises_file_not_found() -> None:
    fs, mock_client = _make_fs()
    mock_client.get_blob_client.return_value.get_blob_properties.side_effect = ResourceNotFoundError
    mock_client.list_blobs.return_value = iter([])
    with pytest.raises(FileNotFoundError):
        fs.rename(fs.path("/missing.txt"), fs.path("/missing.txt"))


def test_pending_copy_at_timeout_is_aborted_and_new_destination_removed(monkeypatch: pytest.MonkeyPatch) -> None:
    from nova_navigator.vfs.filesystems import azure as azure_module

    monkeypatch.setattr(azure_module, "_COPY_TIMEOUT", 0.0)
    fs, mock_client = _make_fs()
    src_blob_client = MagicMock()
    dst_blob_client = MagicMock()
    dst_blob_client.exists.return_value = False
    dst_blob_client.start_copy_from_url.return_value = {"copy_status": "pending", "copy_id": "copy-1"}

    def _get_client(name: str) -> MagicMock:
        return src_blob_client if name == "old.txt" else dst_blob_client

    mock_client.get_blob_client.side_effect = _get_client
    with pytest.raises(OSError, match="did not complete"):
        fs.rename(fs.path("/old.txt"), fs.path("/new.txt"))
    dst_blob_client.abort_copy.assert_called_once_with("copy-1")
    dst_blob_client.delete_blob.assert_called_once()
    src_blob_client.delete_blob.assert_not_called()


def test_failed_copy_keeps_a_destination_that_existed_before() -> None:
    fs, mock_client = _make_fs()
    src_blob_client = MagicMock()
    dst_blob_client = MagicMock()
    dst_blob_client.exists.return_value = True
    dst_blob_client.start_copy_from_url.return_value = {"copy_status": "failed", "copy_id": "copy-2"}

    def _get_client(name: str) -> MagicMock:
        return src_blob_client if name == "old.txt" else dst_blob_client

    mock_client.get_blob_client.side_effect = _get_client
    with pytest.raises(OSError, match="did not complete"):
        fs.rename(fs.path("/old.txt"), fs.path("/new.txt"))
    dst_blob_client.delete_blob.assert_not_called()
    dst_blob_client.abort_copy.assert_not_called()
    src_blob_client.delete_blob.assert_not_called()


@pytest.mark.parametrize("existed", [False, True])
def test_pending_copy_is_abandoned_when_its_status_cannot_be_read(existed: bool) -> None:
    fs, mock_client = _make_fs()
    src_blob_client = MagicMock()
    dst_blob_client = MagicMock()
    dst_blob_client.exists.return_value = existed
    dst_blob_client.start_copy_from_url.return_value = {"copy_status": "pending", "copy_id": "copy-3"}
    dst_blob_client.get_blob_properties.side_effect = ServiceRequestError("status unreachable")

    def _get_client(name: str) -> MagicMock:
        return src_blob_client if name == "old.txt" else dst_blob_client

    mock_client.get_blob_client.side_effect = _get_client
    with pytest.raises(OSError, match="status unreachable"):
        fs.rename(fs.path("/old.txt"), fs.path("/new.txt"))
    dst_blob_client.abort_copy.assert_called_once_with("copy-3")
    assert dst_blob_client.delete_blob.call_count == (0 if existed else 1)
    src_blob_client.delete_blob.assert_not_called()


# ── failed or aborted writes upload nothing ───────────────────────────────────


def test_aborted_write_uploads_nothing() -> None:
    fs, mock_client = _make_fs()
    writer = fs.write(fs.path("/out/file.txt"))
    writer.write(b"partial")
    finish_writer(writer, failed=True)
    mock_client.get_blob_client.return_value.upload_blob.assert_not_called()


def test_failed_spooled_write_uploads_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    fs, mock_client = _make_fs()
    blob_writer_class = type(fs.write(fs.path("/out/file.txt")))

    def failing_write(_self: object, _data: bytes) -> int:
        raise OSError(errno.EIO, "stream broke")

    monkeypatch.setattr(blob_writer_class, "write", failing_write)
    spooled = fs.write_atomic(fs.path("/out/file.txt"))
    spooled.write(b"hello")
    with pytest.raises(OSError, match="stream broke"):
        spooled.close()
    mock_client.get_blob_client.return_value.upload_blob.assert_not_called()
