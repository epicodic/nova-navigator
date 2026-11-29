"""The embedded NovaTextArea follows the Nova theme of the app."""

import pytest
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
    actual = area._theme
    assert actual.syntax_styles["keyword"].color == expected.syntax_styles["keyword"].color
    assert _present(actual.base_style).bgcolor == _present(expected.base_style).bgcolor
    assert _present(actual.gutter_style).color == _present(expected.gutter_style).color
    assert _present(actual.cursor_style).bgcolor == _present(expected.cursor_style).bgcolor
    assert _present(actual.selection_style).bgcolor == _present(expected.selection_style).bgcolor


def _keyword_foreground(area: NovaTextArea) -> object:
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
        dark_keyword = app.area._theme.syntax_styles["keyword"].color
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
async def test_unmounted_editor_is_not_notified_of_theme_changes() -> None:
    app = HostApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        watchers = getattr(app, "__watchers")["theme"]
        assert any(node is app.area for node, _ in watchers)
        await app.area.remove()
        await pilot.pause()
        assert not any(node is app.area for node, _ in getattr(app, "__watchers")["theme"])
        app.theme = "nova-light"
        await pilot.pause()


@pytest.mark.asyncio
async def test_css_fallback_base_color_comes_from_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    """With no color on the widget's own style, the fallback takes the app's foreground, not a literal."""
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
