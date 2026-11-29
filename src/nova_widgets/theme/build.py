"""Build Textual objects from a resolved theme."""

from functools import cache

from rich.style import Style
from textual.theme import Theme
from textual.widgets.text_area import TextAreaTheme

from nova_widgets.theme.loader import load_themes, shipped_themes_dir
from nova_widgets.theme.model import ResolvedTheme
from nova_widgets.theme.schema import FIXED_TOKEN_STYLES, SYNTAX_TOKENS


def filetype_variable(key: str) -> str:
    """Return the CSS variable name (without ``$``) of a file-type color, e.g. ``ft-archive``."""
    return f"ft-{key}"


def terminal_variable(key: str) -> str:
    """Return the CSS variable name (without ``$``) of a terminal palette color, e.g. ``term-red``."""
    return f"term-{key}"


def theme_variables(theme: ResolvedTheme) -> dict[str, str]:
    """Return the extra Textual variables (file-type colors and terminal palette) of a theme."""
    variables = {filetype_variable(key): value for key, value in theme.filetype.items()}
    variables.update({terminal_variable(key): value for key, value in theme.terminal.items()})
    return variables


def build_textual_theme(theme: ResolvedTheme) -> Theme:
    """Build the Textual ``Theme`` for a resolved theme."""
    ui = theme.ui
    return Theme(
        name=theme.name,
        primary=ui["primary"],
        secondary=ui["secondary"],
        accent=ui["accent"],
        warning=ui["warning"],
        error=ui["error"],
        success=ui["success"],
        foreground=ui["foreground"],
        background=ui["background"],
        surface=ui["surface"],
        panel=ui.get("panel"),
        dark=theme.dark,
        variables=theme_variables(theme),
    )


def _token_style(color: str, flags: str) -> Style:
    names = flags.split()
    return Style(color=color, bold="bold" in names or None, italic="italic" in names or None, underline="underline" in names or None)


def build_text_area_theme(theme: ResolvedTheme) -> TextAreaTheme:
    """Build Textual's stock ``TextAreaTheme`` (syntax colors and editor chrome) for a resolved theme."""
    syntax = theme.syntax
    foreground, background = syntax["foreground"], syntax["background"]
    cursor_line = syntax["cursor-line-background"]
    syntax_styles: dict[str, Style] = {}
    for group, entries in SYNTAX_TOKENS.items():
        for token, flags in entries:
            syntax_styles[token] = _token_style(syntax[group], flags)
    for token, flag in FIXED_TOKEN_STYLES.items():
        syntax_styles[token] = Style(bold=flag == "bold" or None, italic=flag == "italic" or None, strike=flag == "strike" or None)
    return TextAreaTheme(
        name=theme.name,
        base_style=Style(color=foreground, bgcolor=background),
        gutter_style=Style(color=syntax["gutter-foreground"], bgcolor=background),
        cursor_style=Style(color=syntax["cursor-foreground"], bgcolor=syntax["cursor-background"]),
        cursor_line_style=Style(bgcolor=cursor_line),
        cursor_line_gutter_style=Style(color=syntax["gutter-foreground"], bgcolor=cursor_line, bold=True),
        bracket_matching_style=Style(color=foreground, bgcolor=syntax["bracket-match-background"]),
        selection_style=Style(color=foreground, bgcolor=syntax["selection-background"]),
        syntax_styles=syntax_styles,
    )


@cache
def _nova_dark_variables() -> dict[str, str]:
    result = load_themes([shipped_themes_dir()])
    return theme_variables(result.themes["nova-dark"])


def variable_defaults() -> dict[str, str]:
    """Return Nova's variables with nova-dark values.

    The app returns this from ``App.get_theme_variable_defaults`` so a stylesheet parsed under any theme resolves every Nova
    variable, and switching to another theme later never raises ``UnresolvedVariableError``.
    """
    return dict(_nova_dark_variables())
