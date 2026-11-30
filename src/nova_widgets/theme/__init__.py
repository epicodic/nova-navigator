"""Theme model, TOML loader and Textual builders (see ``docs/themes.md``)."""

from nova_widgets.theme.build import (
    build_text_area_theme,
    build_textual_theme,
    filetype_variable,
    syntax_variable,
    syntax_variables,
    terminal_variable,
    text_area_theme_from_variables,
    theme_variables,
    variable_defaults,
)
from nova_widgets.theme.colors import ColorError, parse_color
from nova_widgets.theme.install import (
    FALLBACK_THEME,
    SHIPPED_ORDER,
    install_themes,
    ordered_theme_names,
    textual_widgets_css,
)
from nova_widgets.theme.loader import load_themes, shipped_themes_dir
from nova_widgets.theme.model import ResolvedTheme, ThemeError, ThemeLoadResult
from nova_widgets.theme.schema import (
    FILETYPE_KEYS,
    SYNTAX_KEYS,
    SYNTAX_TOKENS,
    TERMINAL_KEYS,
    UI_OPTIONAL_KEYS,
    UI_REQUIRED_KEYS,
)

__all__ = [
    "FALLBACK_THEME",
    "FILETYPE_KEYS",
    "SHIPPED_ORDER",
    "SYNTAX_KEYS",
    "SYNTAX_TOKENS",
    "TERMINAL_KEYS",
    "UI_OPTIONAL_KEYS",
    "UI_REQUIRED_KEYS",
    "ColorError",
    "ResolvedTheme",
    "ThemeError",
    "ThemeLoadResult",
    "build_text_area_theme",
    "build_textual_theme",
    "filetype_variable",
    "install_themes",
    "load_themes",
    "ordered_theme_names",
    "parse_color",
    "shipped_themes_dir",
    "syntax_variable",
    "syntax_variables",
    "terminal_variable",
    "text_area_theme_from_variables",
    "textual_widgets_css",
    "theme_variables",
    "variable_defaults",
]
