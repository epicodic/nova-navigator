"""The embedded NovaTextArea follows the Nova theme of the app."""

import pytest
from rich.color import Color
from rich.style import Style
from textual.app import App, ComposeResult
from textual.theme import Theme
from textual.widgets.text_area import TextAreaTheme as StockTextAreaTheme

from nova_editor.widget._text_area import NovaTextArea
from nova_editor.widget._text_area_theme import TextAreaTheme
from nova_widgets.theme import (
    ResolvedTheme,
    build_text_area_theme,
    build_textual_theme,
    load_themes,
    shipped_themes_dir,
)

SOURCE = "def f() -> int:\n    return 1\n"


def _themes() -> dict[str, ResolvedTheme]:
    return load_themes([shipped_themes_dir()]).themes


class HostApp(App[None]):
    def __init__(self) -> None:
        super().__init__()
        for resolved in _themes().values():
            self.register_theme(build_textual_theme(resolved))
        self.theme = "nova-dark"
        self.area = NovaTextArea(SOURCE, language="python")

    def compose(self) -> ComposeResult:
        yield self.area


def _present(style: Style | None) -> Style:
    assert style is not None
    return style


def _assert_follows(area: NovaTextArea, name: str) -> None:
    expected = build_text_area_theme(_themes()[name])
    actual = area._theme  # no public accessor for the resolved theme; the test reads the private field
    assert actual.syntax_styles["keyword"].color == expected.syntax_styles["keyword"].color
    assert _present(actual.base_style).bgcolor == _present(expected.base_style).bgcolor
    assert _present(actual.gutter_style).color == _present(expected.gutter_style).color
    assert _present(actual.cursor_style).bgcolor == _present(expected.cursor_style).bgcolor
    assert _present(actual.selection_style).bgcolor == _present(expected.selection_style).bgcolor


def _keyword_foreground(area: NovaTextArea) -> Color | None:
    """Foreground of the rendered character inside the keyword 'def' (the highlighter splits it into segments)."""
    strip = area.render_line(0)
    column = strip.text.index("def") + 1
    offset = 0
    for segment in strip:
        end = offset + len(segment.text)
        if offset <= column < end and segment.style is not None:
            return segment.style.color
        offset = end
    raise AssertionError("no segment covers the keyword 'def'")


@pytest.mark.asyncio
async def test_editor_uses_active_theme_and_follows_switches() -> None:
    app = HostApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        _assert_follows(app.area, "nova-dark")
        dark_keyword = app.area._theme.syntax_styles["keyword"].color  # private field: no public accessor for the theme
        dark_base = _present(app.area._theme.base_style).bgcolor
        dark_render = _keyword_foreground(app.area)

        app.theme = "nova-light"
        await pilot.pause()
        _assert_follows(app.area, "nova-light")
        assert app.area._theme.syntax_styles["keyword"].color != dark_keyword
        assert _present(app.area._theme.base_style).bgcolor != dark_base
        assert _keyword_foreground(app.area) != dark_render  # line cache must not serve stale styles

        app.theme = "nova-dark"
        await pilot.pause()
        _assert_follows(app.area, "nova-dark")


@pytest.mark.asyncio
async def test_render_right_after_switch_is_not_served_from_line_cache() -> None:
    """The line-cache key holds no style, so a re-render before the next event-loop tick hits the pre-switch entry."""
    app = HostApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        area = app.area
        area.cursor_blink = False  # blink state is part of the cache key; hold it fixed across the two renders
        await pilot.pause()
        dark_render = _keyword_foreground(area)  # caches line 0 under the nova-dark styles
        app.theme = "nova-light"
        assert _keyword_foreground(area) != dark_render


def _stock_theme() -> Theme:
    """A Textual theme without ``syntax-*`` variables."""
    return Theme(name="plain-test", primary="#336699")


@pytest.mark.asyncio
async def test_stock_textual_theme_falls_back_to_builtin_css_and_recovers() -> None:
    app = HostApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        plain = _stock_theme()
        app.register_theme(plain)
        app.theme = plain.name
        await pilot.pause()
        assert app.area._theme.name == "css"  # no syntax-* variables: the built-in fallback, not a Nova palette
        assert app.area._theme.syntax_styles == {}
        app.theme = "nova-light"
        await pilot.pause()
        _assert_follows(app.area, "nova-light")


@pytest.mark.asyncio
async def test_registered_theme_is_pinned_across_switches() -> None:
    app = HostApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        stock = StockTextAreaTheme(name="pinned", syntax_styles={"keyword": Style(color="#123456")})
        app.area.register_theme(TextAreaTheme.from_textual(stock))
        app.area.theme = "pinned"
        app.theme = "nova-light"
        await pilot.pause()
        assert app.area._theme.syntax_styles["keyword"].color == Style(color="#123456").color


@pytest.mark.asyncio
async def test_unmounted_editor_is_not_notified_of_theme_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    notified: list[NovaTextArea] = []
    original = NovaTextArea._app_theme_changed

    def counting(self: NovaTextArea) -> None:
        notified.append(self)
        original(self)

    # Patched before mounting: the app's theme watcher binds the method when the widget mounts.
    monkeypatch.setattr(NovaTextArea, "_app_theme_changed", counting)
    app = HostApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        app.theme = "nova-light"
        await pilot.pause()
        assert notified.count(app.area) > 0, "positive control: a mounted editor is notified of a switch"
        notified.clear()
        await app.area.remove()
        await pilot.pause()
        app.theme = "nova-dark"
        await pilot.pause()
        assert notified == [], "a removed editor is still notified of a theme switch"


@pytest.mark.asyncio
async def test_css_fallback_base_color_comes_from_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    """With no color on the widget's own style, the fallback takes the app's foreground, not a literal."""
    # Required: NovaTextArea.DEFAULT_CSS always sets `color: $foreground`, so no app path reaches the color-None branch.
    monkeypatch.setattr(NovaTextArea, "rich_style", property(lambda _self: Style(bgcolor="#101010")))
    app = HostApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        app.register_theme(_stock_theme())
        app.theme = "plain-test"
        await pilot.pause()
        app.area.refresh()
        await pilot.pause()
        expected = Style(color=app.get_css_variables()["foreground"]).color
        assert _present(app.area._theme.base_style).color == expected


@pytest.mark.asyncio
async def test_read_only_toggle_keeps_following_the_app_theme() -> None:
    """Setting `read_only` re-applies the theme; it must use the configured name, not the resolved `nova-*` name."""
    app = HostApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        app.area.read_only = True
        await pilot.pause()
        app.area.read_only = False
        await pilot.pause()
        _assert_follows(app.area, "nova-dark")
        app.theme = "nova-light"
        await pilot.pause()
        _assert_follows(app.area, "nova-light")
