"""Scripts are text files, whatever name the MIME database of the host gives them."""

from __future__ import annotations

import mimetypes

import pytest

from nova_navigator.config.filetypes import FileTypeConfig
from nova_navigator.usermenu.context import FileInfo
from nova_navigator.vfs.filesystems import LocalFilesystem
from nova_navigator.vfs.vpath import VPath

_SCRIPTS = [("run.sh", "text/x-sh"), ("run.csh", "text/x-csh"), ("run.tcl", "text/x-tcl")]


@pytest.fixture(autouse=True)
def _newer_mime_database(monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer like a database that registers the scripts as ``application/...`` (Ubuntu 26.04)."""
    database = mimetypes.MimeTypes()
    for suffix, mimetype in ((".sh", "application/x-sh"), (".csh", "application/x-csh"), (".tcl", "application/x-tcl")):
        database.add_type(mimetype, suffix)
    monkeypatch.setattr(mimetypes, "guess_type", database.guess_type)


@pytest.mark.parametrize(("name", "expected"), _SCRIPTS)
def test_script_is_text_for_path_and_user_menu(name: str, expected: str) -> None:
    path = VPath(f"/{name}", LocalFilesystem())
    info = FileInfo(path)

    assert path.guess_mimetype() == expected
    assert info.mimetype == expected


@pytest.mark.parametrize("name", [name for name, _ in _SCRIPTS])
def test_script_belongs_to_the_text_filetype(name: str) -> None:
    assert FileTypeConfig.load().get_section_for_filename(name).section_name == "text"
