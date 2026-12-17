"""Dialog chrome roles (ACT18 C3-C7): rule, collapsible, tabs, error/response titles and popups follow dialog roles."""

from __future__ import annotations

import dataclasses
import re
from pathlib import PurePath
from typing import ClassVar

import pytest
from textual.app import App, ComposeResult
from textual.color import Color

from nova_navigator.dialogs.files_dialog import CopyMoveFilesDialog
from nova_navigator.dialogs.response_dialog import ResponseDialog
from nova_navigator.scheduler import ResponseRequest
from nova_widgets import MessageDialog, PopupWidget, Response
from nova_widgets.theme import (
    SHIPPED_ORDER,
    build_textual_theme,
    load_themes,
    shipped_themes_dir,
    textual_widgets_css,
    theme_variables,
    variable_defaults,
)
from nova_widgets.theme.derive import derived_variables
from nova_widgets.theme.model import ResolvedTheme
from nova_widgets.theme.wcag import contrast_ratio
from tests.nova_widgets.theme.key_sets import CHROME_KEYS, NOVA_DERIVED_ADDITIONS
from tests.nova_widgets.theme.nova_derived_expected import NOVA_DERIVED

_THEMES = load_themes([shipped_themes_dir()]).themes
TITLE_FLOOR = 3.0
# Per-theme floors below TITLE_FLOOR: the measured ratio rounded down at 4 decimals, so a regression below it still fails.
# mc-classic: errdtitle yellow #FDBC4B on the [error] red #ED1515 (default.ini [error]:51-57, DEC-99 R3.2) is what the original draws;
# 2.6428:1; the theme check has no pair for the error-box title, so no entry of contrast_expected.py carries it (documented in docs/themes.md).
TITLE_FLOOR_EXCEPTIONS: dict[str, float] = {"mc-classic": 2.6428}
_DEC97 = "DEC-97: Nova dark Error title is $foreground on the red fill (was $dialog-error-frame)"


class _Host(App[None]):
    CSS_PATH: ClassVar[list[str | PurePath]] = [textual_widgets_css()]

    def __init__(self, theme: ResolvedTheme, kind: str) -> None:
        super().__init__()
        self._kind = kind
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        return iter([])

    async def on_mount(self) -> None:
        if self._kind == "error":
            await self.push_screen(MessageDialog("Hello", title="Error", variant="error"))
        elif self._kind == "response":
            await self.push_screen(ResponseDialog(ResponseRequest(title="Confirm", expected_responses=[Response.YES], message="Sure?")))
        else:
            await self.push_screen(MessageDialog("Hello", title="Confirm"))


def _ratio(first: Color, second: Color) -> float:
    return contrast_ratio(first.rgb, second.rgb)


@pytest.mark.asyncio
async def test_nova_dark_error_title_is_foreground() -> None:
    """DEC-97 allowed difference: Nova dark Error title = $foreground on the red fill."""
    app = _Host(_THEMES["nova-dark"], "error")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        box = app.screen.query_one("#dialog_box")
        assert box.styles.border_title_color.hex == "#E0E0E0", _DEC97
        assert box.styles.border_title_color.hex != "#FEA62B"


@pytest.mark.asyncio
async def test_nova_dark_default_message_box_title_is_untouched() -> None:
    """DEC-98 Q1: the default-variant title is visible today (no red fill) and stays `$dialog-title`."""
    app = _Host(_THEMES["nova-dark"], "default")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        box = app.screen.query_one("#dialog_box")
        assert box.styles.border_title_color.hex == "#FEA62B"
        assert box.styles.background.a == 0  # no red fill: the title is drawn on the screen background


@pytest.mark.asyncio
@pytest.mark.parametrize("name", SHIPPED_ORDER)
@pytest.mark.parametrize("kind", ["error", "response"])
async def test_error_and_response_title_never_equals_own_fill(name: str, kind: str) -> None:
    app = _Host(_THEMES[name], kind)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        box = app.screen.query_one("#dialog_box")
        fill = box.styles.background
        title = box.styles.border_title_color
        assert title.hex != fill.hex, f"{name}/{kind}: title {title.hex} on its own fill"
        floor = TITLE_FLOOR_EXCEPTIONS.get(name, TITLE_FLOOR)
        assert _ratio(title, fill) >= floor, f"{name}/{kind}: title {title.hex} on {fill.hex}"
        variables = app.get_css_variables()
        want = variables["error-box-title"] if kind == "error" else variables["response-title"]
        assert title.hex == Color.parse(want).hex


def test_defaults_of_the_new_keys_equal_today_for_nova_dark() -> None:
    theme = _THEMES["nova-dark"]
    assert not set(CHROME_KEYS) & set(theme.ui)
    variables = theme_variables(theme)
    expected = NOVA_DERIVED["nova-dark"]
    assert variables["collapsible"].upper()[:7] == theme.ui["surface"].upper()[:7]
    assert variables["on-collapsible"] == expected["block-cursor-blurred-foreground"]
    assert variables["on-popup"] == theme.ui["foreground"]
    assert variables["popup-border"] == theme.ui["foreground"]
    textual_panel = build_textual_theme(theme).panel
    assert textual_panel is not None
    assert variables["popup"].upper()[:7] == textual_panel.upper()[:7]


def test_nova_dark_pinned_values_are_unchanged_by_the_new_keys() -> None:
    derived = derived_variables(_THEMES["nova-dark"].ui)
    assert {name: derived[name] for name in NOVA_DERIVED["nova-dark"]} == NOVA_DERIVED["nova-dark"]
    assert set(derived) - set(NOVA_DERIVED["nova-dark"]) <= NOVA_DERIVED_ADDITIONS


@pytest.mark.parametrize("key", CHROME_KEYS)
def test_given_new_keys_win(key: str) -> None:
    base = _THEMES["nova-dark"]
    theme = dataclasses.replace(base, ui={**base.ui, key: "#112233"})
    assert theme_variables(theme)[key].upper() == "#112233"


def test_files_dialog_scopes_rule_and_collapsible_to_dialog_roles() -> None:
    css = CopyMoveFilesDialog.DEFAULT_CSS
    assert "color: $on-dialog 30%" in css
    assert "$foreground 30%" not in css
    assert "background: $collapsible" in css
    assert "color: $on-collapsible" in css


def test_tab_rules_are_scoped_to_the_dialog_box() -> None:
    text = textual_widgets_css().read_text(encoding="utf-8")
    assert re.search(r"^#dialog_box Tab \{\s*color: \$dialog-tab-inactive;", text, re.MULTILINE)
    assert re.search(r"^#dialog_box Tab\.-active \{\s*color: \$dialog-tab;", text, re.MULTILINE)
    assert not [line for line in text.splitlines() if line.lstrip().startswith("Tab {")]


def test_popup_widget_uses_the_popup_roles() -> None:
    """The Nova stylesheet paints popups with the popup roles; the widget's own CSS only has Textual's variables (F5)."""
    own = PopupWidget.DEFAULT_CSS
    assert "$popup" not in own
    assert "background: $panel;" in own
    sheet = textual_widgets_css().read_text(encoding="utf-8")
    assert "PopupWidget {\n    background: $popup;\n    color: $on-popup;\n    border-title-color: $popup-title;\n}" in sheet
    assert "PopupWidget.-framed {\n    border: solid $popup-border;\n}" in sheet
