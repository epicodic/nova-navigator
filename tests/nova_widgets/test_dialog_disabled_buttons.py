"""Disabled dialog buttons keep their previous look unless the theme sets the dialog button keys."""

from __future__ import annotations

from pathlib import PurePath
from typing import ClassVar

import pytest
from rich.color import Color
from rich.segment import Segment
from textual.app import App, ComposeResult
from textual.widgets.button import ButtonVariant

from nova_widgets import Button
from nova_widgets.dialog import ButtonSpec, Dialog
from nova_widgets.response import Response
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir, textual_widgets_css, variable_defaults

VARIANTS: tuple[ButtonVariant, ...] = ("default", "primary", "success", "warning", "error")
_RESPONSES = (
    Response.OK, Response.CANCEL, Response.YES, Response.NO, Response.APPLY,
    Response.CLOSE, Response.RETRY, Response.SAVE, Response.ABORT, Response.IGNORE,
)  # fmt: skip

# (fill, label) of a disabled button per variant, as rendered before the dialog button keys got a disabled rule.
EXPECTED: dict[str, dict[str, tuple[str, str]]] = {
    "nova-dark": {
        "default": ("#171717", "#676767"),
        "primary": ("#0E202E", "#4278A3"),
        "success": ("#1A2A1F", "#669976"),
        "warning": ("#342714", "#B78E55"),
        "error": ("#2A171B", "#975D6B"),
    },
    "nova-light": {
        "default": ("#F1F1F1", "#9C9C9C"),
        "primary": ("#CBDCEA", "#477FA9"),  # ACT18 NL1: primary is now #0178D4
        "success": ("#CEDAD2", "#52785D"),
        "warning": ("#DCD6CB", "#7F6947"),
        "error": ("#E3CFD3", "#945462"),
    },
}


class _Dialog(Dialog):
    def __init__(self) -> None:
        enabled = [ButtonSpec(response=_RESPONSES[i], label=f"E{v}", variant=v) for i, v in enumerate(VARIANTS)]
        disabled = [ButtonSpec(response=_RESPONSES[i + 5], label=f"D{v}", variant=v) for i, v in enumerate(VARIANTS)]
        super().__init__(title="T", buttons=[*enabled, *disabled])


class _ThemedApp(App[None]):
    CSS_PATH: ClassVar[list[str | PurePath]] = [textual_widgets_css()]

    def __init__(self, theme_name: str) -> None:
        super().__init__()
        theme = load_themes([shipped_themes_dir()]).themes[theme_name]
        self.register_theme(build_textual_theme(theme))
        self.theme = theme_name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        return iter([])

    async def on_mount(self) -> None:
        await self.push_screen(_Dialog())


def _hex(color: Color | None) -> str:
    assert color is not None
    r, g, b = color.get_truecolor()
    return f"#{r:02X}{g:02X}{b:02X}"


def _sample(app: App[None], button: Button) -> tuple[str, str]:
    """Return the rendered (fill, label) colours of ``button``."""
    strips = app.screen._compositor.render_strips()
    region = button.region
    row = strips[region.y + 1]
    text = "".join(segment.text for segment in row)
    label_x = text.find(str(button.label), region.x)

    def cell(x: int) -> Segment:
        pos = 0
        for segment in row:
            if pos <= x < pos + len(segment.text):
                return segment
            pos += len(segment.text)
        raise AssertionError(f"no cell at {x}")

    fill = cell(region.x + 1).style
    label = cell(label_x).style
    assert fill is not None
    assert label is not None
    return _hex(fill.bgcolor), _hex(label.color)


async def _render(theme_name: str) -> dict[str, tuple[tuple[str, str], tuple[str, str]]]:
    """Return ``{variant: (enabled, disabled)}`` rendered (fill, label) pairs."""
    app = _ThemedApp(theme_name)
    async with app.run_test(size=(400, 20)) as pilot:
        await pilot.pause()
        buttons = list(app.screen.query(Button))
        for button in buttons[5:]:
            button.disabled = True
        await pilot.pause()
        return {v: (_sample(app, buttons[i]), _sample(app, buttons[i + 5])) for i, v in enumerate(VARIANTS)}


@pytest.mark.asyncio
@pytest.mark.parametrize("theme_name", ["nova-dark", "nova-light"])
async def test_disabled_buttons_without_button_keys_keep_their_previous_look(theme_name: str) -> None:
    rendered = await _render(theme_name)
    assert {v: pair[1] for v, pair in rendered.items()} == EXPECTED[theme_name]


@pytest.mark.asyncio
async def test_disabled_button_with_button_keys_has_a_dimmed_label() -> None:
    rendered = await _render("mc-classic")  # sets dialog-button #FCFCFC and on-dialog-button #232627
    for variant, (_, disabled) in rendered.items():
        assert disabled[0] == "#FCFCFC", variant
        assert disabled[1] != "#232627", variant
