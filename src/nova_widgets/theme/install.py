"""Textual glue: make the Nova themes the only themes of an App and activate one."""

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from textual.app import App

from nova_widgets.theme.build import build_textual_theme
from nova_widgets.theme.model import ResolvedTheme

FALLBACK_THEME = "nova-dark"
SHIPPED_ORDER: tuple[str, ...] = (
    "nova-dark",
    "nova-light",
    "mc-classic",
    "nord",
    "breeze-dark",
    "breeze-classic",
    "oxygen",
    "oxygen-dark",
    "solarized-dark",
    "solarized-light",
)


def ordered_theme_names(names: Iterable[str]) -> list[str]:
    """Return the names with shipped themes first (in shipped order), the others sorted after them.

    Args:
        names: Theme names in any order; duplicates are ignored.

    Returns:
        The theme names in picker order.
    """
    present = set(names)
    shipped = [name for name in SHIPPED_ORDER if name in present]
    return shipped + sorted(present - set(SHIPPED_ORDER))


def install_themes(app: App[Any], themes: Mapping[str, ResolvedTheme], initial: str) -> None:
    """Replace Textual's built-in themes by ``themes`` and activate ``initial``.

    Uses only public ``App`` API. Call it in the app's ``__init__`` so the first frame already has
    the theme. The theme is assigned after registration because Textual validates names on assignment.

    Args:
        app: The application whose themes are replaced.
        themes: The Nova themes to register, by name.
        initial: The name of the theme to activate; must be a key of ``themes``.
    """
    for name in list(app.available_themes):
        app.unregister_theme(name)
    for theme in themes.values():
        app.register_theme(build_textual_theme(theme))
    app.theme = initial


def textual_widgets_css() -> Path:
    """Return the stylesheet with the rules for Textual-owned widgets (``Toast``, ``Tab``) that every Nova app loads."""
    return Path(__file__).with_name("textual_widgets.tcss")
