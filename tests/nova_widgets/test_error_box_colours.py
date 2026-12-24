"""The error message box keys ``error-box``, ``on-error-box`` and ``dialog-error-frame``; absent keys keep the previous look."""

from __future__ import annotations

import dataclasses
from pathlib import PurePath
from typing import ClassVar

import pytest
from textual.app import App, ComposeResult
from textual.color import Color
from textual.design import ColorSystem

from nova_widgets import MessageDialog
from nova_widgets.theme import SHIPPED_ORDER, build_textual_theme, load_themes, shipped_themes_dir, textual_widgets_css, variable_defaults
from nova_widgets.theme.derive import derived_variables
from nova_widgets.theme.model import ResolvedTheme
from nova_widgets.theme.wcag import contrast_ratio

_THEMES = load_themes([shipped_themes_dir()]).themes
_READABLE = 3.0


class _App(App[None]):
    CSS_PATH: ClassVar[list[str | PurePath]] = [textual_widgets_css()]

    def __init__(self, theme: ResolvedTheme) -> None:
        super().__init__()
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        return iter([])

    async def on_mount(self) -> None:
        await self.push_screen(MessageDialog("Hello", title="T", variant="error"))


def _theme(name: str = "nova-dark", **ui: str) -> ResolvedTheme:
    base = _THEMES[name]
    return dataclasses.replace(base, name="error-box-test", ui={**base.ui, **ui})


def _ratio(first: str, second: str) -> float:
    return contrast_ratio(Color.parse(first).rgb, Color.parse(second).rgb)


def test_absent_keys_are_error_darken_3_and_the_dialog_text() -> None:
    ui = _THEMES["nova-dark"].ui
    system = ColorSystem(
        primary=ui["primary"], secondary=ui["secondary"], warning=ui["warning"], error=ui["error"], success=ui["success"],
        accent=ui["accent"], foreground=ui["foreground"], background=ui["background"], surface=ui["surface"], dark=True,
    )  # fmt: skip
    variables = derived_variables(ui)
    assert variables["error-box"].lower() == system.generate()["error-darken-3"].lower()
    assert variables["on-error-box"] == variables["on-dialog"]
    assert variables["dialog-error-frame"] == variables["dialog-frame-error"]


def test_given_keys_win() -> None:
    variables = derived_variables({**_THEMES["nova-dark"].ui, "error-box": "#112233", "on-error-box": "#AABBCC", "dialog-error-frame": "#445566"})
    assert (variables["error-box"], variables["on-error-box"], variables["dialog-error-frame"]) == ("#112233", "#AABBCC", "#445566")


@pytest.mark.asyncio
async def test_without_the_keys_nova_dark_draws_error_darken_3_and_the_dialog_text() -> None:
    app = _App(_theme())
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        box = app.screen.query_one("#dialog_box")
        variables = app.get_css_variables()
        assert box.styles.background.hex == Color.parse(variables["error-darken-3"]).hex
        assert box.styles.color.hex == Color.parse(variables["on-dialog"]).hex


@pytest.mark.asyncio
async def test_given_keys_are_drawn() -> None:
    app = _App(_theme(**{"error-box": "#112233", "on-error-box": "#AABBCC", "dialog-error-frame": "#445566"}))
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        box = app.screen.query_one("#dialog_box")
        assert box.styles.background.hex == "#112233"
        assert box.styles.color.hex == "#AABBCC"
        assert box.styles.border_top[1].hex == "#445566"
        assert box.styles.border_title_color.hex == "#AABBCC"  # ACT18 C6: the title is the box text


@pytest.mark.asyncio
async def test_mc_classic_draws_white_on_red_with_a_white_frame() -> None:
    app = _App(_THEMES["mc-classic"])
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        box = app.screen.query_one("#dialog_box")
        assert box.styles.background.hex == "#ED1515"
        assert box.styles.color.hex == "#FFFFFF"
        assert box.styles.border_top[1].hex == "#FFFFFF"


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_every_shipped_error_box_text_is_readable_on_its_fill(name: str) -> None:
    variables = derived_variables(_THEMES[name].ui)
    ratio = _ratio(variables["on-error-box"], variables["error-box"])
    assert ratio >= _READABLE, f"{name}: {variables['on-error-box']} on {variables['error-box']} is {ratio:.2f}"


def test_nova_dark_sets_none_of_the_keys_and_the_nova_themes_keep_the_fill() -> None:
    assert not {"error-box", "on-error-box", "dialog-error-frame"} & set(_THEMES["nova-dark"].ui)
    for name in ("nova-dark", "nova-light"):  # ACT18 task 5: every original-based theme sets its own error surface (design §3, T7)
        assert "error-box" not in _THEMES[name].ui, name
    for name in SHIPPED_ORDER:
        if name not in ("nova-dark", "nova-light"):
            assert "error-box" in _THEMES[name].ui, name
