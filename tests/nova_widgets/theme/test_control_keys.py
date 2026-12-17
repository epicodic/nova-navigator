"""The input, footer-key, list-cursor-blurred and focus-ring keys (ACT15): an absent key keeps the look it drew before, a given key wins."""

from __future__ import annotations

import dataclasses
from typing import ClassVar

import pytest
from rich.color_triplet import ColorTriplet
from textual.app import App, ComposeResult
from textual.color import TRANSPARENT, Color
from textual.widgets import Footer, ListItem, ListView
from textual.widgets._footer import FooterKey

from nova_widgets.flat_widgets import Input, Select
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir, variable_defaults
from nova_widgets.theme.contrast.resolve import theme_keys
from nova_widgets.theme.derive import derived_variables
from nova_widgets.theme.model import ResolvedTheme
from nova_widgets.theme.schema import UI_OPTIONAL_KEYS

NOVA_DARK: ResolvedTheme = load_themes([shipped_themes_dir()]).themes["nova-dark"]
MINIMAL = {
    "primary": "#0178D4", "secondary": "#004578", "accent": "#FFA62B", "warning": "#FFA62B", "error": "#BA3C5B",
    "success": "#4EBF71", "foreground": "#E0E0E0", "background": "#121212", "surface": "#1E1E1E",
}  # fmt: skip
CONTROL_KEYS = ("input", "on-input", "footer-key", "on-footer-key", "list-cursor-blurred", "focus-ring")
NEW_VARIABLES = ("input", "on-input", "footer-key-background", "footer-key-foreground", "list-cursor-blurred", "focus-fill", "focus-edge", "focus-frame")
RING = "#3DAEE9"


def _primary_quarter() -> str:
    return Color.parse(MINIMAL["primary"]).with_alpha(64 / 255).hex


def test_the_control_keys_are_optional() -> None:
    assert set(CONTROL_KEYS) <= set(UI_OPTIONAL_KEYS)


@pytest.mark.parametrize("key", CONTROL_KEYS)
def test_each_control_key_is_read_from_the_ui_section(key: str) -> None:
    value = "#123456"
    variable = {"footer-key": "footer-key-background", "on-footer-key": "footer-key-foreground", "focus-ring": "focus-frame"}.get(key, key)
    assert derived_variables({**NOVA_DARK.ui, key: value})[variable] == value


def test_absent_input_is_the_surface_and_its_text_is_the_foreground() -> None:
    variables = derived_variables(MINIMAL)
    assert variables["input"] == Color.parse(MINIMAL["surface"]).hex
    assert variables["on-input"] == Color.parse(MINIMAL["foreground"]).hex


def test_absent_footer_key_is_transparent_as_textual_generates_it() -> None:
    assert derived_variables(MINIMAL)["footer-key-background"] == TRANSPARENT.hex


def test_absent_on_footer_key_keeps_the_footer_key_foreground() -> None:
    variables = derived_variables(MINIMAL)
    assert variables["footer-key-foreground"] == Color.parse(MINIMAL["accent"]).hex  # accent reads on the surface panel


def test_absent_list_cursor_blurred_is_the_selected_default() -> None:
    selected = {**MINIMAL, "selected": "#202020"}
    assert derived_variables(MINIMAL)["list-cursor-blurred"] == Color.parse(MINIMAL["primary"]).with_alpha(0.3).hex
    assert derived_variables(selected)["list-cursor-blurred"] == Color.parse("#202020").hex
    assert derived_variables(selected)["block-cursor-blurred-background"] == Color.parse("#202020").hex


def test_given_list_cursor_blurred_decouples_it_from_selected() -> None:
    variables = derived_variables({**MINIMAL, "selected": "#202020", "list-cursor-blurred": "#303030"})
    assert variables["list-cursor-blurred"] == Color.parse("#303030").hex
    assert variables["block-cursor-blurred-background"] == Color.parse("#303030").hex
    assert variables["selected"] == Color.parse("#202020").hex


def test_absent_focus_ring_keeps_the_primary_quarter_fill_and_edge() -> None:
    variables = derived_variables(MINIMAL)
    assert variables["focus-fill"] == _primary_quarter()
    assert variables["focus-edge"] == _primary_quarter()
    assert variables["focus-frame"] == Color.parse(MINIMAL["primary"]).hex


def test_given_focus_ring_is_the_fill_tint_and_the_edge_is_that_fill() -> None:
    variables = derived_variables({**MINIMAL, "focus-ring": RING, "focus-fill-alpha": "30"})
    field = Color.parse(derived_variables(MINIMAL)["input"])
    assert variables["focus-fill"] == field.blend(Color.parse(RING), 0.3).with_alpha(1.0).hex
    assert variables["focus-edge"] == variables["focus-fill"]
    assert variables["focus-frame"] == Color.parse(RING).hex


BUTTON_KEYS = ("dialog-button", "on-dialog-button", "dialog-button-edge", "dialog-button-ring")
BUTTON_VARIABLES = tuple(f"dialog-button-{part}{role}" for part in ("fill", "label", "edge", "focus-fill", "focus-label", "focus-edge") for role in ("", "-primary", "-success", "-warning", "-error"))


def test_the_dialog_button_keys_are_optional() -> None:
    assert set(BUTTON_KEYS) <= set(UI_OPTIONAL_KEYS)


@pytest.mark.parametrize("key", BUTTON_KEYS)
def test_each_dialog_button_key_is_read_from_the_ui_section(key: str) -> None:
    variable = {"dialog-button": "dialog-button-fill", "on-dialog-button": "dialog-button-label", "dialog-button-edge": "dialog-button-edge", "dialog-button-ring": "dialog-button-focus-edge"}[key]
    assert derived_variables({**NOVA_DARK.ui, key: "#123456"})[variable] == "#123456"


@pytest.mark.parametrize("variable", BUTTON_VARIABLES)
@pytest.mark.parametrize("keys", [{}, {"dialog-button": "#111111", "on-dialog-button": "#222222"}, {"dialog-button-ring": "#333333"}, {"dialog-button-edge": "#444444"}, {"dialog-edge": "#555555"}])
def test_every_dialog_button_variable_maps_to_its_theme_keys(variable: str, keys: dict[str, str]) -> None:
    theme = dataclasses.replace(NOVA_DARK, ui={**NOVA_DARK.ui, **keys})
    resolved = theme_keys(variable, theme)
    assert resolved != ()
    assert all(key.removeprefix("ui.") in theme.ui for key in resolved)


@pytest.mark.parametrize("variable", NEW_VARIABLES)
def test_every_new_variable_maps_to_its_theme_key(variable: str) -> None:
    assert theme_keys(variable, NOVA_DARK) != ()


class _ThemedApp(App[None]):
    BINDINGS: ClassVar[list[tuple[str, str, str]]] = [("q", "quit", "Quit")]

    def __init__(self, ui: dict[str, str]) -> None:
        super().__init__()
        theme = dataclasses.replace(NOVA_DARK, name="control-keys", ui={**NOVA_DARK.ui, **ui})
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        yield Input(id="field")
        yield Select([("one", 1)], id="choice")
        yield Footer()
        yield ListView(ListItem(), ListItem(), id="list")


@pytest.mark.asyncio
async def test_focus_ring_fills_a_focused_input_with_the_ring_tint_and_frames_it_in_that_fill() -> None:
    app = _ThemedApp({"focus-ring": RING, "focus-fill-alpha": "30"})
    async with app.run_test() as pilot:
        await pilot.pause()
        field = app.query_one("#field", Input)
        app.query_one("#list", ListView).focus()  # Textual focuses the first input at start-up; measure the unfocused field
        await pilot.pause()
        unfocused = field.styles.background
        field.focus()
        await pilot.pause()
        assert field.styles.background == unfocused.blend(Color.parse(RING), 0.3).with_alpha(1.0)
        # one flat field: the frame is the fill, the ring is not painted around an Input
        assert field.styles.border_top[1] == field.styles.background


@pytest.mark.asyncio
async def test_absent_focus_ring_draws_the_primary_quarter_fill_and_edge() -> None:
    app = _ThemedApp({})
    async with app.run_test() as pilot:
        await pilot.pause()
        field = app.query_one("#field", Input)
        field.focus()
        await pilot.pause()
        assert field.styles.background == Color.parse(_primary_quarter())
        assert field.styles.border_top[1] == Color.parse(_primary_quarter())


@pytest.mark.asyncio
async def test_focus_ring_fills_a_focused_select_and_frames_it_in_that_fill() -> None:
    app = _ThemedApp({"focus-ring": RING})
    async with app.run_test() as pilot:
        await pilot.pause()
        choice = app.query_one("#choice", Select)
        choice.focus()
        await pilot.pause()
        current = choice.query_one("SelectCurrent")
        assert current.styles.border_top[1] == current.styles.background
        assert current.styles.border_top[1].hex.upper() != RING


@pytest.mark.asyncio
async def test_input_key_fills_the_field() -> None:
    app = _ThemedApp({"input": "#2A2A40"})
    async with app.run_test() as pilot:
        await pilot.pause()
        app.query_one("#list", ListView).focus()
        await pilot.pause()
        assert app.query_one("#field", Input).styles.background == Color.parse("#2A2A40")


@pytest.mark.asyncio
async def test_footer_key_key_sets_the_footer_key_cell_fill() -> None:
    app = _ThemedApp({"footer-key": "#FF00FF"})
    async with app.run_test() as pilot:
        await pilot.pause()
        style = app.query_one(Footer).query(FooterKey).first().get_component_rich_style("footer-key--key")
        assert style.bgcolor is not None
        assert style.bgcolor.get_truecolor() == ColorTriplet(255, 0, 255)


@pytest.mark.asyncio
async def test_absent_footer_key_leaves_the_cell_transparent() -> None:
    app = _ThemedApp({})
    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.get_css_variables()["footer-key-background"] == TRANSPARENT.hex


@pytest.mark.asyncio
async def test_list_cursor_blurred_colours_the_blurred_cursor_row() -> None:
    app = _ThemedApp({"selected": "#202020", "list-cursor-blurred": "#303030"})
    async with app.run_test() as pilot:
        await pilot.pause()
        listing = app.query_one("#list", ListView)
        listing.index = 0
        await pilot.pause()
        row = listing.children[0]
        assert row.has_class("-highlight")
        assert row.styles.background == Color.parse("#303030")
