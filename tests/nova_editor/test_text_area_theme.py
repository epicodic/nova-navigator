"""Tests for the vendored TextAreaTheme and its conversion from Textual's stock class."""

import dataclasses

from rich.style import Style
from textual.widgets.text_area import TextAreaTheme as StockTextAreaTheme

from nova_editor.widget._text_area_theme import TextAreaTheme
from nova_widgets.theme import build_text_area_theme, load_themes, shipped_themes_dir


def test_field_names_match_textual_stock_class() -> None:
    vendored = {f.name for f in dataclasses.fields(TextAreaTheme)}
    stock = {f.name for f in dataclasses.fields(StockTextAreaTheme)}
    assert vendored == stock, "Textual changed TextAreaTheme: update from_textual and the vendored class"


def test_from_textual_copies_every_field() -> None:
    resolved = load_themes([shipped_themes_dir()]).themes["nova-dark"]
    stock = build_text_area_theme(resolved)
    converted = TextAreaTheme.from_textual(stock)
    assert isinstance(converted, TextAreaTheme)
    for f in dataclasses.fields(stock):
        if f.init:
            assert getattr(converted, f.name) == getattr(stock, f.name), f.name
    assert converted.syntax_styles == stock.syntax_styles
    assert converted.syntax_styles is not stock.syntax_styles


def test_from_textual_does_not_share_the_syntax_dict() -> None:
    stock = StockTextAreaTheme(name="x", syntax_styles={"keyword": Style(color="#112233")})
    converted = TextAreaTheme.from_textual(stock)
    converted.syntax_styles["keyword"] = Style(color="#445566")
    assert stock.syntax_styles["keyword"] == Style(color="#112233")


def test_only_the_css_theme_is_built_in() -> None:
    assert [t.name for t in TextAreaTheme.builtin_themes()] == ["css"]
    assert TextAreaTheme.get_builtin_theme("css") is not None
    for removed in ("monokai", "dracula", "vscode_dark", "github_light"):
        assert TextAreaTheme.get_builtin_theme(removed) is None


def test_css_fallback_theme_has_no_syntax_styles() -> None:
    css = TextAreaTheme.get_builtin_theme("css")
    assert css is not None
    assert css.syntax_styles == {}
