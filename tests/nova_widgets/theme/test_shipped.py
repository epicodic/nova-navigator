import pytest
from textual.app import App, ComposeResult
from textual.color import Color
from textual.theme import BUILTIN_THEMES
from textual.widgets import Static

from nova_navigator.themes.contrast_pairs import PAIRS
from nova_widgets.theme import (
    FILETYPE_KEYS,
    ResolvedTheme,
    build_text_area_theme,
    build_textual_theme,
    load_themes,
    shipped_themes_dir,
    theme_variables,
    variable_defaults,
)
from nova_widgets.theme.contrast import check_theme
from tests.nova_navigator.themes import contrast_expected

EXPECTED = {
    "nova-dark",
    "nova-light",
    "mc-classic",
    "nord",
    "solarized-dark",
    "solarized-light",
    "breeze-dark",
    "breeze-classic",
    "oxygen",
    "oxygen-dark",
}


@pytest.fixture(scope="module")
def themes() -> dict[str, ResolvedTheme]:
    result = load_themes([shipped_themes_dir()])
    assert [str(e) for e in result.errors] == []
    return result.themes


def test_shipped_files_are_the_shipped_themes() -> None:
    names = sorted(entry.name for entry in shipped_themes_dir().iterdir() if entry.name.endswith(".toml"))
    assert names == sorted(f"{name}.toml" for name in EXPECTED)


def test_shipped_themes_load_without_errors(themes: dict[str, ResolvedTheme]) -> None:
    assert set(themes) == EXPECTED


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_shipped_theme_builds(themes: dict[str, ResolvedTheme], name: str) -> None:
    theme = themes[name]
    assert build_textual_theme(theme).name == name
    assert build_text_area_theme(theme).name == name
    assert set(theme.filetype) == set(FILETYPE_KEYS)


def test_dark_flags(themes: dict[str, ResolvedTheme]) -> None:
    assert {name for name, theme in themes.items() if not theme.dark} == {"nova-light", "solarized-light", "breeze-classic", "oxygen"}


def test_nova_dark_matches_todays_look(themes: dict[str, ResolvedTheme]) -> None:
    theme = themes["nova-dark"]
    # 732fa39 ran Textual's "textual-dark" (textual/theme.py:71-80, textual 8.2.8) plus derived background/surface;
    # panel #242F38 is textual-dark's generated panel; border-blurred #808080 is the pane frame (`round grey`).
    assert theme.ui == {
        "primary": "#0178D4", "secondary": "#004578", "accent": "#FFA62B", "warning": "#FFA62B", "error": "#BA3C5B",
        "success": "#4EBF71", "foreground": "#E0E0E0", "background": "#121212", "surface": "#1E1E1E",
        "border-blurred": "#808080", "panel": "#242F38",
        "compare-left-only": "#FD971F", "compare-right-only": "#58D1EB", "compare-different": "#F4005F",
        "response-background": "#8B0000",
        # what 732fa39 drew (Textual's auto 87% over the cursor fill, alpha dropped by Rich: pure white)
        "on-cursor": "#FFFFFF",
        # DEC-106/DEC-107: Delete takes the red the overwrite prompt draws today (no original)
        "destructive-box": "#8B0000", "on-destructive-box": "#E0E0E0", "destructive-title": "#E0E0E0",
    }  # fmt: skip
    # nn.tcss:46 and :53; every other file type equals the foreground (no section colors today)
    assert theme.filetype["executable"] == "#88FF88"
    assert theme.filetype["broken-symlink"] == "#FF8888"
    assert {v for k, v in theme.filetype.items() if k not in ("executable", "broken-symlink")} == {"#E0E0E0"}
    # nova-dark [terminal] values: the shipped palette the terminal colors are checked against
    terminal = theme.terminal
    assert [terminal[k] for k in ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white", "bright-black")] == [
        "#000000", "#AB4642", "#A1B56C", "#FEA62B", "#2871C5", "#BA8BAF", "#86C1B9", "#FFFFFF", "#444444",
    ]  # fmt: skip
    # ACT9 T4: the default terminal colors match the pre-theme screenshot (Rich's export defaults, #D9D9D9 / #0C0C0C)
    assert terminal["foreground"] == "#D9D9D9"
    assert terminal["background"] == "#0C0C0C"
    # editor chrome of the "css" TextArea theme under textual-dark
    syntax = theme.syntax
    chrome_keys = (
        "foreground", "background", "gutter-foreground", "cursor-foreground", "cursor-background", "cursor-line-background",
        "selection-background", "bracket-match-background",
    )  # fmt: skip
    assert [syntax[k] for k in chrome_keys] == [
        "#E0E0E0", "#1E1E1E", "#6B6B6B", "#121212", "#E0E0E0", "#262626", "#27496F", "#585858",
    ]  # fmt: skip
    assert syntax["comment"] == "#6A9955"
    assert syntax["keyword"] == "#C586C0"
    assert syntax["string"] == "#CE9178"
    assert syntax["marker"] == "#6E7681"


def _generated(theme: ResolvedTheme) -> dict[str, str]:
    return build_textual_theme(theme).to_color_system().generate()


def test_nova_dark_boost_and_hover_equal_textual_dark(themes: dict[str, ResolvedTheme]) -> None:
    """Textual computes boost only without a panel; nova-dark sets one and must still get textual-dark's boost."""
    textual_dark = BUILTIN_THEMES["textual-dark"].to_color_system().generate()
    generated = _generated(themes["nova-dark"])
    assert generated["boost"] == textual_dark["boost"] == "#FFFFFF0A"
    assert generated["block-hover-background"] == textual_dark["block-hover-background"] == "#FFFFFF19"


@pytest.mark.parametrize("name", ["nova-dark", "nord", "solarized-dark", "breeze-dark", "oxygen-dark", "mc-classic"])
def test_dark_theme_with_a_panel_gets_the_boost_textual_computes_without_one(themes: dict[str, ResolvedTheme], name: str) -> None:
    theme = themes[name]
    assert "panel" in theme.ui
    boost = Color.parse(theme.ui["background"]).get_contrast_text(1.0).with_alpha(0.04)
    generated = _generated(theme)
    assert generated["boost"] == boost.hex
    assert generated["block-hover-background"] == boost.with_alpha(0.1).hex


@pytest.mark.parametrize("name", ["breeze-classic", "oxygen", "solarized-light"])
def test_light_theme_boost_stays_transparent(themes: dict[str, ResolvedTheme], name: str) -> None:
    generated = _generated(themes[name])
    assert Color.parse(generated["boost"]).a == 0
    assert generated["block-hover-background"] == "#00000019"  # black 10%: Textual's own value, a light theme darkens on hover


def test_variable_defaults_cover_every_theme(themes: dict[str, ResolvedTheme]) -> None:
    defaults = variable_defaults()
    assert defaults == theme_variables(themes["nova-dark"])
    for theme in themes.values():
        assert set(theme_variables(theme)) == set(defaults)
    defaults["ft-archive"] = "#000000"
    assert variable_defaults()["ft-archive"] != "#000000"


class _SwitchApp(App[None]):
    CSS = "Static { color: $ft-archive; }"

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        yield Static("x")


@pytest.mark.asyncio
async def test_switching_theme_after_startup_resolves_variables(themes: dict[str, ResolvedTheme]) -> None:
    app = _SwitchApp()
    app.register_theme(build_textual_theme(themes["mc-classic"]))
    async with app.run_test() as pilot:
        await pilot.pause()
        app.theme = "mc-classic"
        await pilot.pause()
        assert app.query_one(Static).styles.color == Color.parse(themes["mc-classic"].filetype["archive"])


def test_themes_are_package_data() -> None:
    import nova_widgets.theme as package

    assert package.shipped_themes_dir().is_dir()


@pytest.mark.parametrize("name", ["nova-dark", "nova-light"])
def test_nova_themes_pass_the_contrast_check_without_exceptions(themes: dict[str, ResolvedTheme], name: str) -> None:
    report = check_theme(themes[name], PAIRS)
    assert report.errors == ()
    proposed = contrast_expected.EXPECTED.get("nova-light", {})  # ACT15 proposals; state findings are not in this PAIRS-only check
    expected = set() if name == "nova-dark" else {pair_id for pair_id in proposed if not pair_id.startswith("state.")}  # nova-light: ACT15 proposals only
    assert {finding.pair_id for finding in report.findings} == expected
