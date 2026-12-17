"""Both apps load the shared stylesheet for Textual-owned widgets (ACT11, DEC-41 ruling 6)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path, PurePath

from nova_editor.app import NovaEditApp
from nova_navigator.nova_navigator import NovaNavigator
from nova_widgets.theme import textual_widgets_css


def _names(css_path: str | PurePath | Sequence[str | PurePath] | None) -> list[str]:
    if css_path is None:
        return []
    paths = [css_path] if isinstance(css_path, (str, PurePath)) else css_path
    return [Path(path).name for path in paths]


def test_the_stylesheet_exists_and_scopes_controls_to_dialogs() -> None:
    text = textual_widgets_css().read_text(encoding="utf-8")
    assert "#dialog_box" in text
    assert "Toast {" not in text  # ACT14: Toast and Tab use Textual's defaults as at 732fa39
    assert "#dialog_box Tab {" in text  # the Tab rules are scoped to dialogs (ACT18 C5)
    assert not [line for line in text.splitlines() if line.lstrip().startswith("Tab {")]


def test_navigator_and_editor_apps_load_it() -> None:
    for host in (NovaNavigator, NovaEditApp):
        assert "textual_widgets.tcss" in _names(host.CSS_PATH), host.__name__
