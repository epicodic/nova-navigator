"""The hint bar keys (hintbar-label, hintbar-key, on-hintbar-key): absent keys keep the bar as it was, given keys colour it."""

from __future__ import annotations

import dataclasses

import pytest
from rich.style import Style
from rich.text import Text
from textual.app import App, ComposeResult

from nova_widgets.action import Action
from nova_widgets.keymap.hint_bar import HintBar
from nova_widgets.keymap.key_sequence import KeyFormatStyle
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir, variable_defaults
from nova_widgets.theme.derive import derived_variables
from nova_widgets.theme.model import ResolvedTheme

NOVA_DARK: ResolvedTheme = load_themes([shipped_themes_dir()]).themes["nova-dark"]
GIVEN = {"hintbar-label": "#102030", "hintbar-key": "#304050", "on-hintbar-key": "#F0E0D0"}


class _App(App[None]):
    def __init__(self, ui: dict[str, str], without: tuple[str, ...] = ()) -> None:
        super().__init__()
        kept = {key: value for key, value in NOVA_DARK.ui.items() if key not in without}
        theme = dataclasses.replace(NOVA_DARK, name="hint-bar-keys", ui={**kept, **ui})
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        yield HintBar()


def _chips(bar: HintBar) -> list[Style | str]:
    action = Action("Copy", id="browser.copy", shortcut="f5", show=True)
    action.set_shortcut("f5")
    bar.set_hints([action], KeyFormatStyle.CLASSIC)
    text = bar.render()
    assert isinstance(text, Text)
    return [span.style for span in text.spans if " F5 " in text.plain[span.start : span.end]]


def test_absent_keys_derive_the_foreground_labels_and_reverse_chip_colours() -> None:
    variables = derived_variables(NOVA_DARK.ui)
    assert variables["hintbar-label"] == "#E0E0E0"
    assert variables["hintbar-key"] == variables["hintbar-label"]
    assert variables["on-hintbar-key"].lower() == NOVA_DARK.ui["panel"].lower()


@pytest.mark.parametrize(("key", "variable"), [("hintbar-label", "hintbar-label"), ("hintbar-key", "hintbar-key"), ("on-hintbar-key", "on-hintbar-key")])
def test_each_key_is_read_from_the_ui_section(key: str, variable: str) -> None:
    assert derived_variables({**NOVA_DARK.ui, key: "#123456"})[variable] == "#123456"


@pytest.mark.asyncio
async def test_absent_keys_keep_the_bold_reverse_chip() -> None:
    app = _App({})
    async with app.run_test() as pilot:
        await pilot.pause()
        assert _chips(app.query_one(HintBar)) == ["bold reverse"]


@pytest.mark.asyncio
async def test_absent_keys_keep_the_reverse_chip_for_a_theme_with_a_menubar_but_no_panel() -> None:
    app = _App({"menubar": "#203040"}, without=("panel",))
    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.current_theme.panel is None
        assert _chips(app.query_one(HintBar)) == ["bold reverse"]


@pytest.mark.asyncio
async def test_given_keys_colour_label_and_chip() -> None:
    app = _App(GIVEN)
    async with app.run_test() as pilot:
        await pilot.pause()
        bar = app.query_one(HintBar)
        (chip,) = _chips(bar)
        assert isinstance(chip, Style)
        assert chip.color is not None
        assert chip.color.get_truecolor().hex.upper() == GIVEN["on-hintbar-key"]
        assert chip.bgcolor is not None
        assert chip.bgcolor.get_truecolor().hex.upper() == GIVEN["hintbar-key"]
        assert chip.bold
        assert bar.styles.color.hex.upper() == GIVEN["hintbar-label"]
