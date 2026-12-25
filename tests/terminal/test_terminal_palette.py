"""Tests for the terminal palette lookup and its use by the Terminal widget."""

import pytest
from pyte.screens import Char
from rich.style import Style
from textual.app import App, ComposeResult

from nova_navigator.terminal.palette import PYTE_COLOR_KEYS, TerminalPalette
from nova_navigator.terminal.terminal import Terminal
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir, theme_variables, variable_defaults
from tests.terminal.test_terminal import FakePtyBackend

THEME_NAMES = ("nova-dark", "nova-light")


def _variables(name: str) -> dict[str, str]:
    theme = load_themes([shipped_themes_dir()]).themes[name]
    return theme_variables(theme)


def test_themes_differ_in_green() -> None:
    assert _variables("nova-dark")["term-green"] != _variables("nova-light")["term-green"]


@pytest.mark.parametrize("theme_name", THEME_NAMES)
@pytest.mark.parametrize("pyte_name", sorted(PYTE_COLOR_KEYS))
def test_named_colors_resolve_to_theme_variables(theme_name: str, pyte_name: str) -> None:
    variables = _variables(theme_name)
    palette = TerminalPalette.from_variables(variables)
    expected = variables[f"term-{PYTE_COLOR_KEYS[pyte_name]}"]
    assert palette.resolve(pyte_name, background=False) == expected
    assert palette.resolve(pyte_name, background=True) == expected


def test_pyte_names_cover_normal_bright_and_typo() -> None:
    assert PYTE_COLOR_KEYS["brown"] == "yellow"
    assert PYTE_COLOR_KEYS["brightbrown"] == "bright-yellow"
    assert PYTE_COLOR_KEYS["brightred"] == "bright-red"
    assert PYTE_COLOR_KEYS["bfightmagenta"] == "bright-magenta"
    assert len(set(PYTE_COLOR_KEYS.values())) == 16


@pytest.mark.parametrize("theme_name", THEME_NAMES)
def test_default_uses_terminal_foreground_and_background(theme_name: str) -> None:
    variables = _variables(theme_name)
    palette = TerminalPalette.from_variables(variables)
    assert palette.resolve("default", background=False) == variables["term-foreground"]
    assert palette.resolve("default", background=True) == variables["term-background"]


@pytest.mark.parametrize("theme_name", THEME_NAMES)
def test_hex_colors_pass_through_unchanged(theme_name: str) -> None:
    palette = TerminalPalette.from_variables(_variables(theme_name))
    assert palette.resolve("ff0000", background=False) == "#ff0000"
    assert palette.resolve("FF0000", background=True) == "#FF0000"


@pytest.mark.parametrize("theme_name", THEME_NAMES)
def test_seven_hex_digits_are_not_a_color(theme_name: str) -> None:
    palette = TerminalPalette.from_variables(_variables(theme_name))
    assert palette.resolve("0000001", background=False) == "0000001"
    assert palette.resolve("0000001", background=True) == "0000001"


def test_unknown_name_passes_through() -> None:
    palette = TerminalPalette.from_variables({})
    assert palette.resolve("not-a-color", background=False) == "not-a-color"


def test_missing_variables_fall_back_to_nova_dark() -> None:
    defaults = variable_defaults()
    palette = TerminalPalette.from_variables({})
    assert palette.resolve("red", background=False) == defaults["term-red"]
    assert palette.resolve("default", background=True) == defaults["term-background"]


def _hex(style: Style) -> str:
    assert style.color is not None
    return style.color.get_truecolor().hex.lower()


def _terminal_with_palette(theme_name: str) -> Terminal:
    terminal = Terminal("/bin/sh", backend=FakePtyBackend())
    terminal._palette = TerminalPalette.from_variables(_variables(theme_name))
    return terminal


@pytest.mark.parametrize("theme_name", THEME_NAMES)
def test_char_rich_style_uses_theme_for_ansi_and_bright(theme_name: str) -> None:
    variables = _variables(theme_name)
    terminal = _terminal_with_palette(theme_name)
    green = terminal.char_rich_style(Char("X", fg="green"))
    bright = terminal.char_rich_style(Char("X", fg="brightgreen", bold=True))
    assert _hex(green) == variables["term-green"].lower()
    assert _hex(bright) == variables["term-bright-green"].lower()
    assert bright.bold is True  # a bright name must no longer drop attributes


@pytest.mark.parametrize("theme_name", THEME_NAMES)
def test_char_rich_style_default_and_explicit_colors(theme_name: str) -> None:
    variables = _variables(theme_name)
    terminal = _terminal_with_palette(theme_name)
    default = terminal.char_rich_style(Char("X"))
    assert _hex(default) == variables["term-foreground"].lower()
    assert default.bgcolor is not None
    assert default.bgcolor.get_truecolor().hex.lower() == variables["term-background"].lower()
    assert _hex(terminal.char_rich_style(Char("X", fg="ff0000"))) == "#ff0000"


class PaletteApp(App[None]):
    """Minimal app with both shipped Nova themes registered."""

    def __init__(self, terminal: Terminal) -> None:
        super().__init__()
        self._terminal = terminal

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        yield self._terminal

    def on_mount(self) -> None:
        for theme in load_themes([shipped_themes_dir()]).themes.values():
            self.register_theme(build_textual_theme(theme))
        self.theme = "nova-dark"


def _x_style(terminal: Terminal, y: int) -> Style:
    """Return the style of the first rendered segment on row ``y`` that contains an ``X``."""
    return next(seg.style for seg in terminal.render_line(y) if "X" in seg.text and seg.style is not None)


@pytest.mark.asyncio
async def test_theme_switch_recolors_live_display_and_scrollback() -> None:
    # Shipped themes share term-red, so this test uses green, which differs between them.
    terminal = Terminal("/bin/sh", backend=FakePtyBackend(), scrollback_lines=500)
    app = PaletteApp(terminal)
    async with app.run_test(size=(40, 10)) as pilot:
        await pilot.pause()
        dark = _variables("nova-dark")
        light = _variables("nova-light")
        # enough lines to push rows into scrollback; the last line stays on the live display
        terminal._feed_stdout("".join(f"\x1b[32mX{i}\r\n" for i in range(60)))
        terminal._feed_stdout("\x1b[92mX\x1b[0m")
        terminal._rebuild_display()
        await pilot.pause()
        assert len(terminal._history) > 0
        # The 10-row viewport shows either history or the live screen, so each is checked at its own scroll position.
        terminal.scroll_to(y=0, animate=False, force=True, immediate=True)
        await pilot.pause()
        assert _hex(_x_style(terminal, 0)) == dark["term-green"].lower()  # row 0 is a history row

        app.theme = "nova-light"
        await pilot.pause()

        assert _hex(_x_style(terminal, 0)) == light["term-green"].lower()  # scrollback recolored
        terminal.scroll_end(animate=False, force=True, immediate=True)
        await pilot.pause()
        last = terminal.size.height - 1
        assert _hex(_x_style(terminal, last)) == light["term-bright-green"].lower()  # live display recolored


@pytest.mark.asyncio
@pytest.mark.parametrize("theme_name", THEME_NAMES)
async def test_explicit_256_and_truecolor_render_as_sent(theme_name: str) -> None:
    terminal = Terminal("/bin/sh", backend=FakePtyBackend())
    app = PaletteApp(terminal)
    async with app.run_test(size=(40, 10)) as pilot:
        app.theme = theme_name
        await pilot.pause()
        terminal._feed_stdout("\x1b[38;5;196mX\r\n\x1b[38;2;255;0;0mX\r\n")
        terminal._rebuild_display()
        # Without scrollback the view sits at the bottom of the 24-row screen; show its top rows.
        terminal.scroll_to(y=0, animate=False, force=True, immediate=True)
        await pilot.pause()
        assert _hex(_x_style(terminal, 0)) == "#ff0000"
        assert _hex(_x_style(terminal, 1)) == "#ff0000"


@pytest.mark.asyncio
@pytest.mark.parametrize("theme_name", THEME_NAMES)
async def test_default_text_and_ansi_follow_active_theme(theme_name: str) -> None:
    terminal = Terminal("/bin/sh", backend=FakePtyBackend())
    app = PaletteApp(terminal)
    async with app.run_test(size=(40, 10)) as pilot:
        app.theme = theme_name
        await pilot.pause()
        variables = _variables(theme_name)
        terminal._feed_stdout("X\r\n\x1b[32mX\x1b[0m\r\n")
        terminal._rebuild_display()
        # Without scrollback the view sits at the bottom of the 24-row screen; show its top rows.
        terminal.scroll_to(y=0, animate=False, force=True, immediate=True)
        await pilot.pause()
        plain = _x_style(terminal, 0)
        green = _x_style(terminal, 1)
        assert _hex(plain) == variables["term-foreground"].lower()
        assert plain.bgcolor is not None
        assert plain.bgcolor.get_truecolor().hex.lower() == variables["term-background"].lower()
        assert _hex(green) == variables["term-green"].lower()
