"""Build Textual objects from a resolved theme."""

from collections.abc import Mapping
from functools import cache

from rich.style import Style
from textual.color import Color
from textual.design import ColorSystem
from textual.theme import Theme
from textual.widgets.text_area import TextAreaTheme

from nova_widgets.theme.derive import derived_variables
from nova_widgets.theme.loader import load_themes, shipped_themes_dir
from nova_widgets.theme.model import ResolvedTheme
from nova_widgets.theme.schema import FIXED_TOKEN_STYLES, SYNTAX_KEYS, SYNTAX_TOKENS

_POPUP_LIGHTEN_STEP = 0.075  # ColorSystem's luminosity_spread (0.15) / 2


def filetype_variable(key: str) -> str:
    """Return the CSS variable name (without ``$``) of a file-type color, e.g. ``ft-archive``."""
    return f"ft-{key}"


def terminal_variable(key: str) -> str:
    """Return the CSS variable name (without ``$``) of a terminal palette color, e.g. ``term-red``."""
    return f"term-{key}"


def _generated(theme: ResolvedTheme) -> dict[str, str]:
    """Return the variables Textual generates for a theme's colours, as the ``Theme`` it builds from them would."""
    ui = theme.ui
    system = ColorSystem(
        primary=ui["primary"], secondary=ui["secondary"], warning=ui["warning"], error=ui["error"], success=ui["success"],
        accent=ui["accent"], foreground=ui["foreground"], background=ui["background"], surface=ui["surface"], dark=theme.dark,
    )  # fmt: skip
    return system.generate()


def _boost_variables(theme: ResolvedTheme) -> dict[str, str]:
    """Return the ``boost`` family and ``block-hover-background`` as Textual computes them for a theme without a panel.

    Textual only computes ``boost`` when no ``panel`` is set; with a panel it is transparent, so list, tree and option hover
    would darken a dark theme instead of lightening it. A theme with a panel gets the value its panel-less twin has.
    """
    generated = _generated(theme)
    return {name: value for name, value in generated.items() if name == "boost" or name.startswith(("boost-", "block-hover-"))}


def theme_variables(theme: ResolvedTheme) -> dict[str, str]:
    """Return the extra Textual variables (boost, file-type colors, terminal palette, derived colors) of a theme."""
    variables = _boost_variables(theme)
    variables.update({filetype_variable(key): value for key, value in theme.filetype.items()})
    variables.update({terminal_variable(key): value for key, value in theme.terminal.items()})
    variables.update(derived_variables(theme.ui))
    # A popup panel is Textual's `$panel`: the key when given, else the panel key, else the generated panel.
    popup = theme.ui.get("popup") or theme.ui.get("panel") or _generated(theme)["panel"]
    variables["popup"] = popup
    # Textual's `-lighten-N` steps (half the luminosity spread each) of the popup colour, for rows and buttons inside a popup.
    for step in (1, 2):
        variables[f"popup-lighten-{step}"] = Color.parse(popup).lighten(_POPUP_LIGHTEN_STEP * step).hex
    if "panel" not in theme.ui:
        # Textual generates the panel itself (with the dark boost), whatever the menu bar sets
        panel = _generated(theme)["panel"]
        if "menubar" not in theme.ui:
            # the menu bar draws `$menubar`, so it is that colour
            variables["menubar"] = panel
        if "hintbar-key" not in theme.ui and "on-hintbar-key" not in theme.ui:
            # the bar's key text is its panel
            variables["on-hintbar-key"] = panel
    return variables


def syntax_variable(key: str) -> str:
    """Return the Textual theme variable name that carries the ``[syntax]`` key ``key``, e.g. ``syntax-string``."""
    return f"syntax-{key}"


def syntax_variables(theme: ResolvedTheme) -> dict[str, str]:
    """Return one ``syntax-<key>`` variable per ``[syntax]`` key; derived data, not a user-facing key."""
    return {syntax_variable(key): theme.syntax[key] for key in SYNTAX_KEYS}


def build_textual_theme(theme: ResolvedTheme) -> Theme:
    """Build the Textual ``Theme`` for a resolved theme."""
    ui = theme.ui
    variables = {**theme_variables(theme), **syntax_variables(theme)}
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
        variables=variables,
    )


def _token_style(color: str, flags: str) -> Style:
    names = flags.split()
    return Style(color=color, bold="bold" in names or None, italic="italic" in names or None, underline="underline" in names or None)


def _build_text_area_theme(name: str, syntax: Mapping[str, str]) -> TextAreaTheme:
    foreground, background = syntax["foreground"], syntax["background"]
    cursor_line = syntax["cursor-line-background"]
    # Textual's `text-area--cursor-gutter` is `$foreground 60%` over the cursor line; `gutter-foreground` colours the other lines.
    cursor_number = Color.parse(cursor_line).blend(Color.parse(foreground), 0.6).hex
    syntax_styles: dict[str, Style] = {}
    for group, entries in SYNTAX_TOKENS.items():
        for token, flags in entries:
            syntax_styles[token] = _token_style(syntax[group], flags)
    for token, flag in FIXED_TOKEN_STYLES.items():
        syntax_styles[token] = Style(bold=flag == "bold" or None, italic=flag == "italic" or None, strike=flag == "strike" or None)
    return TextAreaTheme(
        name=name,
        base_style=Style(color=foreground, bgcolor=background),
        gutter_style=Style(color=syntax["gutter-foreground"], bgcolor=background),
        cursor_style=Style(color=syntax["cursor-foreground"], bgcolor=syntax["cursor-background"]),
        cursor_line_style=Style(bgcolor=cursor_line),
        cursor_line_gutter_style=Style(color=cursor_number, bgcolor=cursor_line, bold=True),
        bracket_matching_style=Style(color=foreground, bgcolor=syntax["bracket-match-background"]),
        selection_style=Style(color=foreground, bgcolor=syntax["selection-background"]),
        syntax_styles=syntax_styles,
    )


def build_text_area_theme(theme: ResolvedTheme) -> TextAreaTheme:
    """Build Textual's stock ``TextAreaTheme`` (syntax colors and editor chrome) for a resolved theme."""
    return _build_text_area_theme(theme.name, theme.syntax)


def text_area_theme_from_variables(name: str, variables: Mapping[str, str]) -> TextAreaTheme | None:
    """Rebuild the ``TextAreaTheme`` from ``syntax-*`` theme variables; ``None`` if any syntax key is missing."""
    syntax: dict[str, str] = {}
    for key in SYNTAX_KEYS:
        value = variables.get(syntax_variable(key))
        if value is None:
            return None
        syntax[key] = value
    return _build_text_area_theme(name, syntax)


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
