from collections.abc import Callable
from pathlib import Path

import pytest
from rich.style import Style
from textual.app import App, ComposeResult
from textual.color import Color
from textual.theme import Theme
from textual.widgets import Static

from nova_widgets.theme import (
    FILETYPE_KEYS,
    SYNTAX_KEYS,
    SYNTAX_TOKENS,
    TERMINAL_KEYS,
    ResolvedTheme,
    build_text_area_theme,
    build_textual_theme,
    filetype_variable,
    load_themes,
    shipped_themes_dir,
    syntax_variable,
    syntax_variables,
    terminal_variable,
    text_area_theme_from_variables,
    theme_variables,
)
from nova_widgets.theme.derive import derived_variables


@pytest.fixture
def theme(tmp_path: Path, complete: Callable[..., dict[str, dict[str, str]]], render: Callable[..., str]) -> ResolvedTheme:
    sections = complete("#102030")
    sections["ui"]["background"] = "#000001"
    sections["filetype"]["archive"] = "#AA0000"
    sections["syntax"]["string"] = "#00AA00"
    (tmp_path / "t.toml").write_text(render(sections, dark=False), encoding="utf-8")
    result = load_themes([tmp_path])
    assert result.errors == []
    return result.themes["t"]


def _hex(style: Style) -> str:
    assert style.color is not None
    return style.color.get_truecolor().hex.upper()


def test_variable_names() -> None:
    assert filetype_variable("archive") == "ft-archive"
    assert filetype_variable("broken-symlink") == "ft-broken-symlink"
    assert terminal_variable("bright-black") == "term-bright-black"


def test_theme_variables(theme: ResolvedTheme) -> None:
    variables = theme_variables(theme)
    assert variables["ft-archive"] == "#AA0000"
    assert variables["term-red"] == "#102030"
    derived = derived_variables(theme.ui)
    boost = {"boost", "block-hover-background", *(f"boost-{shade}-{step}" for shade in ("lighten", "darken") for step in (1, 2, 3))}
    expected = {filetype_variable(key) for key in FILETYPE_KEYS} | {terminal_variable(key) for key in TERMINAL_KEYS} | set(derived) | {"popup", "popup-lighten-1", "popup-lighten-2"} | boost
    assert set(variables) == expected
    assert variables["on-dialog"] == derived["on-dialog"]


def test_build_textual_theme(theme: ResolvedTheme) -> None:
    built = build_textual_theme(theme)
    assert built.name == "t"
    assert built.dark is False
    assert built.primary == "#102030"
    assert built.background == "#000001"
    assert built.panel is None
    assert built.variables == {**theme_variables(theme), **syntax_variables(theme)}


def test_build_textual_theme_uses_panel_when_given(theme: ResolvedTheme) -> None:
    with_panel = ResolvedTheme(theme.name, theme.dark, {**theme.ui, "panel": "#222222"}, theme.filetype, theme.terminal, theme.syntax)
    assert build_textual_theme(with_panel).panel == "#222222"


def test_build_text_area_theme_chrome(theme: ResolvedTheme) -> None:
    built = build_text_area_theme(theme)
    assert built.name == "t"
    assert built.base_style is not None
    assert built.base_style.bgcolor is not None
    assert built.cursor_line_gutter_style is not None
    assert built.cursor_line_gutter_style.bold is True
    assert built.selection_style is not None
    assert built.bracket_matching_style is not None


def test_current_line_number_is_the_foreground_at_60_percent_over_the_cursor_line(theme: ResolvedTheme) -> None:
    """Textual's `text-area--cursor-gutter` (`$foreground 60%`), as 732fa39 drew it: #959595 for Nova dark's #E0E0E0 on #262626."""
    syntax = theme.syntax
    built = build_text_area_theme(theme)
    assert built.cursor_line_gutter_style is not None
    expected = Color.parse(syntax["cursor-line-background"]).blend(Color.parse(syntax["foreground"]), 0.6).hex
    assert _hex(built.cursor_line_gutter_style) == expected.upper()
    assert built.gutter_style is not None
    assert _hex(built.gutter_style) == syntax["gutter-foreground"].upper()  # other lines keep the key


def test_nova_dark_current_line_number_equals_732fa39() -> None:
    nova_dark = load_themes([shipped_themes_dir()]).themes["nova-dark"]
    style = build_text_area_theme(nova_dark).cursor_line_gutter_style
    assert style is not None
    assert _hex(style) == "#959595"


def test_build_text_area_theme_syntax(theme: ResolvedTheme) -> None:
    styles = build_text_area_theme(theme).syntax_styles
    for entries in SYNTAX_TOKENS.values():
        for token, _ in entries:
            assert token in styles
    assert _hex(styles["string"]) == "#00AA00"
    assert _hex(styles["string.documentation"]) == "#00AA00"
    assert styles["yaml.field"].bold is True
    assert styles["info_string"].bold is True
    assert styles["info_string"].italic is True
    assert styles["link.uri"].underline is True
    assert styles["toml.datetime"].italic is True
    assert styles["bold"].bold is True
    assert styles["italic"].italic is True
    assert styles["strikethrough"].strike is True


class _CssApp(App[None]):
    CSS = "Static { color: $ft-archive; background: $term-red; }"

    def __init__(self, theme: ResolvedTheme) -> None:
        super().__init__()
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def compose(self) -> ComposeResult:
        yield Static("x")


@pytest.mark.asyncio
async def test_custom_variables_resolve_in_css(theme: ResolvedTheme) -> None:
    app = _CssApp(theme)
    async with app.run_test() as pilot:
        await pilot.pause()
        static = app.query_one(Static)
        assert static.styles.color == Color.parse("#AA0000")
        assert static.styles.background == Color.parse("#102030")


def test_syntax_variables_cover_every_syntax_key(theme: ResolvedTheme) -> None:
    variables = syntax_variables(theme)
    assert set(variables) == {syntax_variable(key) for key in SYNTAX_KEYS}
    assert variables["syntax-string"] == "#00AA00"
    assert all(name.startswith("syntax-") for name in variables)


def test_build_textual_theme_carries_syntax_variables(theme: ResolvedTheme) -> None:
    built = build_textual_theme(theme)
    assert syntax_variables(theme).items() <= built.variables.items()
    assert theme_variables(theme).items() <= built.variables.items()


def test_theme_variables_does_not_contain_syntax(theme: ResolvedTheme) -> None:
    assert not any(name.startswith("syntax-") for name in theme_variables(theme))


@pytest.mark.parametrize("name", sorted(load_themes([shipped_themes_dir()]).themes))
def test_text_area_theme_from_variables_matches_direct_build(name: str) -> None:
    resolved = load_themes([shipped_themes_dir()]).themes[name]
    rebuilt = text_area_theme_from_variables(name, build_textual_theme(resolved).variables)
    assert rebuilt == build_text_area_theme(resolved)


def test_text_area_theme_from_variables_returns_none_when_a_key_is_missing(theme: ResolvedTheme) -> None:
    variables = syntax_variables(theme)
    del variables[syntax_variable("keyword")]
    assert text_area_theme_from_variables("t", variables) is None
    assert text_area_theme_from_variables("t", {}) is None


def test_build_textual_theme_derives_border_blurred_when_absent(theme: ResolvedTheme) -> None:
    assert "border-blurred" not in theme.ui
    assert build_textual_theme(theme).variables["border-blurred"] == derived_variables(theme.ui)["border-blurred"]


def test_build_textual_theme_overrides_border_blurred_when_given(theme: ResolvedTheme) -> None:
    given = ResolvedTheme(theme.name, theme.dark, {**theme.ui, "border-blurred": "#808080"}, theme.filetype, theme.terminal, theme.syntax)
    assert build_textual_theme(given).variables["border-blurred"] == "#808080"


class _BorderApp(App[None]):
    CSS = "Static { border: round $border-blurred; }"

    def __init__(self, theme: Theme) -> None:
        super().__init__()
        self.register_theme(theme)
        self.theme = theme.name

    def compose(self) -> ComposeResult:
        yield Static("x")


@pytest.mark.asyncio
async def test_border_blurred_absent_renders_derived_value(theme: ResolvedTheme) -> None:
    built = build_textual_theme(theme)
    derived = built.to_color_system().generate()["border-blurred"]
    app = _BorderApp(built)
    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.query_one(Static).styles.border_top[1] == Color.parse(derived)


@pytest.mark.asyncio
async def test_border_blurred_present_renders_given_value(theme: ResolvedTheme) -> None:
    given = ResolvedTheme(theme.name, theme.dark, {**theme.ui, "border-blurred": "#808080"}, theme.filetype, theme.terminal, theme.syntax)
    app = _BorderApp(build_textual_theme(given))
    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.query_one(Static).styles.border_top[1] == Color.parse("#808080")


@pytest.mark.parametrize("name", sorted(load_themes([shipped_themes_dir()]).themes))
def test_popup_lighten_follows_the_panel_shade_when_popup_is_the_panel(name: str) -> None:
    """Without a popup key `$popup-lighten-N` is what `$panel-lighten-N` was, so Jobs rows and "Clear all" look as before."""
    resolved = load_themes([shipped_themes_dir()]).themes[name]
    if "popup" in resolved.ui:
        pytest.skip("the theme sets its own popup colour")
    built = build_textual_theme(resolved)
    textual = built.to_color_system().generate()
    variables = theme_variables(resolved)
    assert variables["popup"] == textual["panel"]
    for step in (1, 2):
        assert variables[f"popup-lighten-{step}"] == textual[f"panel-lighten-{step}"]


def test_popup_lighten_derives_from_the_popup_key(theme: ResolvedTheme) -> None:
    with_popup = ResolvedTheme(theme.name, theme.dark, {**theme.ui, "popup": "#202020"}, theme.filetype, theme.terminal, theme.syntax)
    variables = theme_variables(with_popup)
    assert variables["popup-lighten-1"] == Color.parse("#202020").lighten(0.075).hex
    assert variables["popup-lighten-2"] == Color.parse("#202020").lighten(0.15).hex
