from __future__ import annotations

from pathlib import PurePath
from typing import ClassVar

import pytest
from textual.app import App, ComposeResult
from textual.color import Color
from textual.geometry import Region
from textual.widgets import Button

from nova_widgets import PopupWidget
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir


class _TestPopup(PopupWidget):
    SHOW_CLOSE_BUTTON = True

    def __init__(self) -> None:
        super().__init__(title="Test", position=(0, 0))


class _PopupTestApp(App[None]):
    def __init__(self, popup: PopupWidget) -> None:
        super().__init__()
        self._popup = popup

    def compose(self) -> ComposeResult:
        yield self._popup


@pytest.mark.asyncio
async def test_close_button_absent_when_show_close_button_false() -> None:
    class _NoBtn(PopupWidget):
        SHOW_CLOSE_BUTTON = False

        def __init__(self) -> None:
            super().__init__(title="X", position=(0, 0))

    popup = _NoBtn()
    async with _PopupTestApp(popup).run_test() as pilot:
        await pilot.pause()
        w = popup.outer_size.width
        strips = popup.render_lines(Region(0, 0, w, popup.outer_size.height))
        top_text = strips[0].text
        assert "🗙" not in top_text


@pytest.mark.asyncio
async def test_close_button_present_when_show_close_button_true() -> None:
    popup = _TestPopup()
    async with _PopupTestApp(popup).run_test() as pilot:
        await pilot.pause()
        w = popup.outer_size.width
        strips = popup.render_lines(Region(0, 0, w, popup.outer_size.height))
        top_text = strips[0].text
        assert "🗙" in top_text


@pytest.mark.asyncio
async def test_close_button_at_top_right() -> None:
    popup = _TestPopup()
    async with _PopupTestApp(popup).run_test() as pilot:
        await pilot.pause()
        w = popup.outer_size.width
        strips = popup.render_lines(Region(0, 0, w, popup.outer_size.height))
        top_text = strips[0].text
        # Slot " 🗙 " is 3 cells wide, placed before pad+corner (2 cells)
        # So positions w-5..w-3 are space, glyph, space; top_text[w-4] == "🗙"
        assert top_text[w - 4] == "🗙"


class FocusableOverlay(PopupWidget, can_focus=True):
    """OverlayWidget subclass with focus enabled, for keyboard binding tests."""


class RemovePopup(PopupWidget):
    CLOSE_ACTION = PopupWidget.CloseAction.REMOVE


class KeepPopup(PopupWidget):
    CLOSE_ACTION = PopupWidget.CloseAction.KEEP


class OverlayTestApp(App[None]):
    CSS = """
    Screen {
        layers: base above;
    }
    """

    def __init__(self, overlay: PopupWidget) -> None:
        super().__init__()
        self._overlay = overlay

    def compose(self) -> ComposeResult:
        yield Button("Background", id="bg")
        yield self._overlay

    def on_mount(self) -> None:
        self._overlay.focus()


@pytest.mark.asyncio
async def test_overlay_mounts_with_correct_title() -> None:
    overlay = PopupWidget("My Title", (0, 0))
    app = OverlayTestApp(overlay)
    async with app.run_test() as pilot:
        await pilot.pause()
        assert overlay.border_title == "My Title"


@pytest.mark.asyncio
async def test_overlay_mounts_with_correct_position() -> None:
    overlay = PopupWidget("Test", (5, 10))
    app = OverlayTestApp(overlay)
    async with app.run_test() as pilot:
        await pilot.pause()
        assert overlay.offset == (5, 10)


@pytest.mark.asyncio
async def test_show_makes_overlay_visible() -> None:
    overlay = PopupWidget("Test", (0, 0))
    app = OverlayTestApp(overlay)
    async with app.run_test() as pilot:
        await pilot.pause()
        overlay.display = False
        overlay.show()
        await pilot.pause()
        assert overlay.display is True


@pytest.mark.asyncio
async def test_hide_makes_overlay_invisible() -> None:
    overlay = PopupWidget("Test", (0, 0))
    app = OverlayTestApp(overlay)
    async with app.run_test() as pilot:
        await pilot.pause()
        overlay.hide()
        await pilot.pause()
        assert overlay.display is False


@pytest.mark.asyncio
async def test_close_with_hide_action_hides_overlay() -> None:
    overlay = PopupWidget("Test", (0, 0))
    app = OverlayTestApp(overlay)
    async with app.run_test() as pilot:
        await pilot.pause()
        overlay.close()
        await pilot.pause()
        assert overlay.display is False
        assert len(app.query(PopupWidget)) == 1


@pytest.mark.asyncio
async def test_close_with_remove_action_removes_overlay_from_dom() -> None:
    overlay = RemovePopup("Test", (0, 0))
    app = OverlayTestApp(overlay)
    async with app.run_test() as pilot:
        await pilot.pause()
        overlay.close()
        await pilot.pause()
        assert len(app.query(PopupWidget)) == 0


@pytest.mark.asyncio
async def test_close_with_none_action_leaves_overlay_visible() -> None:
    overlay = KeepPopup("Test", (0, 0))
    app = OverlayTestApp(overlay)
    async with app.run_test() as pilot:
        await pilot.pause()
        overlay.close()
        await pilot.pause()
        assert overlay.display is True
        assert len(app.query(PopupWidget)) == 1


@pytest.mark.asyncio
async def test_escape_key_closes_overlay_when_close_on_escape_true() -> None:
    overlay = FocusableOverlay("Test", (0, 0))
    app = OverlayTestApp(overlay)
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        assert overlay.display is False


@pytest.mark.asyncio
async def test_close_restores_focus_to_saved_widget() -> None:
    overlay = PopupWidget("Test", (0, 0))
    app = OverlayTestApp(overlay)
    async with app.run_test() as pilot:
        await pilot.pause()
        bg = app.query_one("#bg", Button)
        bg.focus()
        await pilot.pause()
        overlay.focus()
        await pilot.pause()
        overlay.close()
        await pilot.pause()
        assert app.focused is bg


@pytest.mark.asyncio
async def test_popup_foreground_and_border_follow_the_theme() -> None:
    popup = _TestPopup()
    app = _PopupTestApp(popup)
    themes = load_themes([shipped_themes_dir()]).themes
    for name in ("nova-dark", "nova-light"):
        app.register_theme(build_textual_theme(themes[name]))
    async with app.run_test() as pilot:
        await pilot.pause()
        app.theme = "nova-dark"
        await pilot.pause()
        dark_color = popup.styles.color
        dark_border = popup.styles.border_top[1]
        app.theme = "nova-light"
        await pilot.pause()
        assert popup.styles.color != dark_color  # `$on-popup` follows the theme
        assert popup.styles.border_top[1] != dark_border  # `$popup-border` follows the theme


@pytest.mark.asyncio
@pytest.mark.usefixtures("plain_host_defaults")
async def test_popup_starts_in_a_bare_app_without_the_nova_variables() -> None:
    """nova_widgets works standalone: Textual's own theme has no `$popup`, `$on-popup` or `$popup-border`."""
    popup = _TestPopup()
    app = _PopupTestApp(popup)
    assert app.theme == "textual-dark"
    async with app.run_test() as pilot:
        await pilot.pause()
        assert "popup" not in app.theme_variables
        assert popup.styles.background.hex == Color.parse(app.theme_variables["panel"]).hex
        assert popup.outer_size.width > 0


@pytest.mark.asyncio
async def test_popup_takes_the_popup_roles_under_a_nova_theme_stylesheet() -> None:
    from nova_widgets.theme import textual_widgets_css

    class _NovaApp(_PopupTestApp):
        CSS_PATH: ClassVar[list[str | PurePath]] = [textual_widgets_css()]

    popup = _TestPopup()
    app = _NovaApp(popup)
    themes = load_themes([shipped_themes_dir()]).themes
    app.register_theme(build_textual_theme(themes["nova-dark"]))
    app.theme = "nova-dark"
    async with app.run_test() as pilot:
        await pilot.pause()
        variables = app.theme_variables
        assert popup.styles.background.hex == variables["popup"].upper()
        assert popup.styles.color.hex == variables["on-popup"].upper()
        assert popup.styles.border_top[1].hex == variables["popup-border"].upper()
