import sys
from pathlib import Path

import pytest
from textual.app import App

from nova_widgets.theme import variable_defaults

# Redirect __pycache__ to avoid polluting the source tree.
# This mirrors the PYTHONPYCACHEPREFIX set by activate.sh, but takes effect
# for pytest runs even without sourcing activate.sh.
sys.pycache_prefix = str(Path(__file__).parent.parent / ".cache" / "pycache")

collect_ignore_glob = ["cleanup/*"]
# Common fixtures for all tests

_TEXTUAL_DEFAULTS = App.get_theme_variable_defaults


@pytest.fixture(autouse=True)
def _nova_variable_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give every test ``App`` the Nova CSS variables, as ``NovaNavigator`` and ``NovaEditApp`` have them."""

    def with_nova_defaults(self: App[object]) -> dict[str, str]:
        return {**_TEXTUAL_DEFAULTS(self), **variable_defaults()}

    monkeypatch.setattr(App, "get_theme_variable_defaults", with_nova_defaults)


@pytest.fixture
def plain_host_defaults(_nova_variable_defaults: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Restore Textual's own ``get_theme_variable_defaults``, so a test sees what a host without an override gets."""
    monkeypatch.setattr(App, "get_theme_variable_defaults", _TEXTUAL_DEFAULTS)
