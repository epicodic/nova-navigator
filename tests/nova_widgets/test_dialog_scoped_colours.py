"""Dialog-scoped ``[ui]`` keys colour the dialog frame, title and widget edges; absent keys keep the previous look (DEC-46)."""

from __future__ import annotations

import dataclasses
from pathlib import PurePath
from typing import ClassVar

import pytest
from textual.app import App, ComposeResult
from textual.color import Color
from textual.widgets import Input
from textual.widgets.button import ButtonVariant

from nova_widgets import Button, MessageDialog
from nova_widgets.message_box import MessageBoxVariant
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir, textual_widgets_css, variable_defaults
from nova_widgets.theme.model import ResolvedTheme

SCOPED = {
    "dialog": "#AAAAAA", "on-fill": "#000000", "dialog-border": "#010101", "dialog-title": "#020202", "dialog-edge": "#030303",
    "dialog-primary": "#040404", "dialog-success": "#050505", "dialog-warning": "#060606", "dialog-error": "#070707",
}  # fmt: skip


class _App(App[None]):
    CSS_PATH: ClassVar[list[str | PurePath]] = [textual_widgets_css()]

    def __init__(self, theme: ResolvedTheme, variant: MessageBoxVariant) -> None:
        super().__init__()
        self._variant = variant
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        return iter([])

    async def on_mount(self) -> None:
        dialog = MessageDialog("Hello", title="T", variant=self._variant)
        await self.push_screen(dialog)


def _theme(**ui: str) -> ResolvedTheme:
    base = load_themes([shipped_themes_dir()]).themes["nova-dark"]
    return dataclasses.replace(base, name="dialog-scoped", ui={**base.ui, **ui})


def _border(app: App[None]) -> Color:
    return app.screen.query_one("#dialog_box").styles.border_top[1]


def _title(app: App[None]) -> Color:
    return app.screen.query_one("#dialog_box").styles.border_title_color


@pytest.mark.asyncio
async def test_dialog_border_and_title_follow_their_keys() -> None:
    app = _App(_theme(**SCOPED), "default")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        assert _border(app) == Color.parse("#010101")
        assert _title(app) == Color.parse("#020202")


@pytest.mark.asyncio
@pytest.mark.parametrize(("variant", "key"), [("success", "dialog-success"), ("warning", "dialog-warning"), ("error", "dialog-error")])
async def test_message_box_variants_follow_their_keys(variant: MessageBoxVariant, key: str) -> None:
    app = _App(_theme(**SCOPED), variant)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        assert _border(app) == Color.parse(SCOPED[key])
        # ACT18 C6: the error title is the box text (`$on-error-box`), the other variants keep the frame colour
        expected = Color.parse(app.get_css_variables()["on-error-box"]) if variant == "error" else Color.parse(SCOPED[key])
        assert _title(app) == expected


@pytest.mark.asyncio
async def test_focused_button_edge_and_input_edge_follow_their_keys() -> None:
    app = _App(_theme(**SCOPED), "default")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        button = app.screen.query("Button").first()
        button.focus()
        await pilot.pause()
        assert button.styles.border_top[1] == Color.parse("#040404")
        box = app.screen.query_one("#dialog_box")
        field = Input()
        await box.mount(field)
        await pilot.pause()
        assert field.styles.border_top[1] == Color.parse("#030303")


@pytest.mark.asyncio
@pytest.mark.parametrize("variant", ["default", "success", "warning", "error"])
async def test_without_the_keys_the_previous_colours_are_drawn(variant: MessageBoxVariant) -> None:
    theme = _theme()
    app = _App(theme, variant)
    accent = Color.parse(app.get_css_variables()["accent"])  # absent keys: the 732fa39 frame and title (round $accent, #FEA62B)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        assert _border(app) == accent
        assert _title(app) == (Color.parse(app.get_css_variables()["on-error-box"]) if variant == "error" else accent)  # ACT18 C6 / DEC-97
        button = app.screen.query("Button").first()
        button.focus()
        await pilot.pause()
        assert button.styles.border_top[1] == Color.parse(theme.ui["primary"])
        field = Input()
        await app.screen.query_one("#dialog_box").mount(field)
        await pilot.pause()
        assert field.styles.border_top[1] == Color.parse(theme.ui["surface"])  # dialog-edge defaults to the surface tone


@pytest.mark.asyncio
@pytest.mark.parametrize("variant", ["primary", "success", "warning", "error"])
@pytest.mark.parametrize("given", [False, True])
async def test_unfocused_role_button_edge_is_its_muted_fill_unless_dialog_edge_is_given(variant: ButtonVariant, given: bool) -> None:
    """732fa39: `block $<role>-muted` (the fill of the button); a given `dialog-edge` colours every unfocused edge."""
    theme = _theme(**({"dialog-edge": "#030303"} if given else {}))
    app = _App(theme, "default")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        button = Button("Go", variant=variant)
        await app.screen.query_one("#dialog_box").mount(button)
        await pilot.pause()
        expected = Color.parse("#030303") if given else Color.parse(app.get_css_variables()[f"{variant}-muted"])
        assert button.styles.border_top[1] == expected
        assert button.styles.background == Color.parse(app.get_css_variables()[f"{variant}-muted"])


BUTTON_KEYS = {"dialog-button": "#FCFCFC", "on-dialog-button": "#232627", "dialog-button-edge": "#FCFCFC"}
RING = "#3DAEE9"


@pytest.mark.asyncio
@pytest.mark.parametrize("variant", ["default", "primary", "success", "warning", "error"])
async def test_unfocused_button_takes_the_dialog_button_keys(variant: ButtonVariant) -> None:
    app = _App(_theme(**BUTTON_KEYS), "default")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        button = Button("Go", variant=variant)
        await app.screen.query_one("#dialog_box").mount(button)
        await pilot.pause()
        assert button.styles.background == Color.parse("#FCFCFC")
        assert button.styles.color == Color.parse("#232627")
        assert button.styles.border_top[1] == Color.parse("#FCFCFC")  # dialog-button-edge = the fill: no visible frame


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["nova-dark", "nova-light"])
@pytest.mark.parametrize("variant", ["default", "primary", "success", "warning", "error"])
async def test_without_the_button_keys_textuals_variant_colours_are_drawn(name: str, variant: ButtonVariant) -> None:
    """The defaults reproduce `$<role>-muted` / `$text-<role>` (and `$surface` / `auto 90%` for the default button)."""
    base = load_themes([shipped_themes_dir()]).themes[name]
    app = _App(dataclasses.replace(base, name="dialog-scoped"), "default")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        variables = app.get_css_variables()
        button = Button("Go", variant=variant)
        await app.screen.query_one("#dialog_box").mount(button)
        await pilot.pause()
        outside = Button("Out", variant=variant)  # not inside the dialog box: Textual's own rules
        await app.screen.mount(outside)
        await pilot.pause()
        assert button.styles.background == outside.styles.background
        assert button.styles.color == outside.styles.color
        if variant != "default":
            assert button.styles.background == Color.parse(variables[f"{variant}-muted"])
            assert button.styles.color == Color.parse(variables[f"text-{variant}"])


@pytest.mark.asyncio
@pytest.mark.parametrize("variant", ["default", "primary", "success", "warning", "error"])
async def test_dialog_button_keys_do_not_reach_buttons_outside_a_dialog(variant: ButtonVariant) -> None:
    app = _App(_theme(**BUTTON_KEYS), "default")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        outside = Button("Out", variant=variant)
        await app.screen.mount(outside)
        await pilot.pause()
        assert outside.styles.background != Color.parse("#FCFCFC")
        assert outside.styles.color != Color.parse("#232627")


@pytest.mark.asyncio
@pytest.mark.parametrize("variant", ["default", "primary", "success", "warning", "error"])
async def test_ring_is_the_focused_fill_and_edge_with_the_ring_label(variant: ButtonVariant) -> None:
    """Focus shows by fill (ACT18, C1): the ring colour fills the focused button and frames it; no ring is drawn."""
    app = _App(_theme(**BUTTON_KEYS, **{"dialog-button-ring": RING, "on-dialog-button-ring": "#101112"}), "default")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        button = Button("Go", variant=variant)
        await app.screen.query_one("#dialog_box").mount(button)
        await pilot.pause()
        button.focus()
        await pilot.pause()
        assert button.styles.background == Color.parse(RING)
        assert button.styles.color == Color.parse("#101112")
        assert button.styles.border_top[1] == Color.parse(RING)


@pytest.mark.asyncio
@pytest.mark.parametrize("variant", ["default", "primary", "success", "warning", "error"])
async def test_without_a_ring_the_focused_button_keeps_the_role_fill(variant: ButtonVariant) -> None:
    theme = _theme(**BUTTON_KEYS)
    app = _App(theme, "default")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        button = Button("Go", variant=variant)
        await app.screen.query_one("#dialog_box").mount(button)
        await pilot.pause()
        button.focus()
        await pilot.pause()
        role = "primary" if variant == "default" else variant
        variables = app.get_css_variables()
        assert button.styles.background == Color.parse(variables[role])
        assert button.styles.color == Color.parse(variables[f"on-{role}"])
        assert button.styles.border_top[1] == Color.parse(variables[f"dialog-{role}"])


@pytest.mark.asyncio
async def test_button_edge_frames_buttons_only_and_dialog_edge_keeps_the_fields() -> None:
    """`dialog-button-edge` colours the unfocused button frame; an input still takes `dialog-edge` (ACT16, DEC-77)."""
    app = _App(_theme(**{"dialog-edge": "#030303", "dialog-button-edge": "#0A0B0C"}), "default")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        box = app.screen.query_one("#dialog_box")
        button, field = Button("Go"), Input()
        await box.mount(button, field)
        await pilot.pause()
        assert button.styles.border_top[1] == Color.parse("#0A0B0C")
        assert field.styles.border_top[1] == Color.parse("#030303")


@pytest.mark.asyncio
@pytest.mark.parametrize("variant", ["default", "primary", "success", "warning", "error"])
async def test_absent_button_edge_falls_back_to_the_dialog_edge(variant: ButtonVariant) -> None:
    app = _App(_theme(**{"dialog-edge": "#030303"}), "default")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        button = Button("Go", variant=variant)
        await app.screen.query_one("#dialog_box").mount(button)
        await pilot.pause()
        assert button.styles.border_top[1] == Color.parse("#030303")
