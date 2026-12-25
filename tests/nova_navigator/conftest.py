"""Shared test setup for nova_navigator tests."""

import mimetypes
from collections.abc import Iterator

import pytest

from nova_navigator.config import conf_, get_config_file_path
from nova_navigator.icons import ICONS, IconSet


@pytest.fixture(autouse=True, scope="session")
def initialize_app_globals() -> None:
    """Initialize the global config and icon set, as main() normally does."""
    conf_.load_all_configs()
    ICONS.load_icons(get_config_file_path("icons.csv"))
    ICONS.set_variant(IconSet.Variants.NERDFONT)


@pytest.fixture(autouse=True, scope="session")
def _builtin_mime_types() -> Iterator[None]:
    """Guess file types from Python's own table only: the rendered references must not depend on the host."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(mimetypes, "knownfiles", [])
        mimetypes.init()
        yield
    mimetypes.init()
