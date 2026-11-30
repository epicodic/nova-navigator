import pytest
from textual.app import App, ComposeResult
from textual.color import Color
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
    # Textual "textual-dark" (textual/theme.py:71-80) plus derived background/surface.
    # ACT11 retune: primary, error and the new cursor key differ from textual-dark so that the contrast check passes.
    assert theme.ui == {
        "primary": "#2A95EC", "secondary": "#004578", "accent": "#FFA62B", "warning": "#FFA62B", "error": "#F58AA0",
        "success": "#4EBF71", "foreground": "#E0E0E0", "background": "#121212", "surface": "#1E1E1E",
        "border-blurred": "#8A8A8A", "cursor": "#42301A", "panel": "#242F38",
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
        "#E0E0E0", "#1E1E1E", "#8E8E8E", "#121212", "#E0E0E0", "#262626", "#27496F", "#585858",
    ]  # fmt: skip
    assert syntax["comment"] == "#6A9955"
    assert syntax["keyword"] == "#C586C0"
    assert syntax["string"] == "#CE9178"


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
    assert [finding.pair_id for finding in report.findings] == []
