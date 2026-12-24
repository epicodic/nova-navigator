"""Nova dark renders byte-identically to its look before the palette themes."""

from __future__ import annotations

import fcntl
import hashlib
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from nova_navigator.config import conf_
from tests.nova_navigator.themes.nova_dark_identity import NOVA_DARK_SVG_SHA256
from tools import theme_screenshots as ts

# The pane header prints the sample path and the pinned hashes were made at /tmp/nova-theme-identity,
# so the root is that fixed path: built from the separator (not gettempdir) so a TMPDIR cannot move it.
ROOT = Path(os.sep) / "tmp" / "nova-theme-identity"
# Parallel workers and test runs share that path, so each render holds this lock. The file is kept: deleting a lock
# file that another run waits on races.
LOCK_PATH = ROOT.with_name(ROOT.name + ".lock")


@pytest.fixture(autouse=True)
def _restore_global_config() -> Iterator[None]:
    """Renders load configs into the global ``conf_``; restore its state so later tests see none of it."""
    previous = dict(vars(conf_))
    yield
    vars(conf_).clear()
    vars(conf_).update(previous)


@pytest.mark.parametrize("view", sorted(NOVA_DARK_SVG_SHA256))
def test_nova_dark_svg_is_byte_identical(view: str, tmp_path: Path) -> None:
    with LOCK_PATH.open("w") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        assert ts.main(["--out", str(tmp_path), "--root", str(ROOT), "--themes", "nova-dark", "--views", view]) == 0
    svg = (tmp_path / f"{view}-nova-dark.svg").read_bytes()
    assert hashlib.sha256(svg).hexdigest() == NOVA_DARK_SVG_SHA256[view]
