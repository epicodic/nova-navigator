"""Textual glue: make the Nova themes the only themes of an App and activate the initial one."""

from __future__ import annotations

from textual.app import App

from nova_navigator.themes.service import ThemeService
from nova_widgets.theme import build_textual_theme


def install_themes(app: App[None], service: ThemeService) -> None:
    """Replace Textual's built-in themes by the service's Nova themes and activate the initial one.

    Uses only public ``App`` API (``available_themes``, ``unregister_theme``, ``register_theme``,
    ``theme``). Call it right after ``App.__init__``; the theme must be assigned after registration
    because Textual validates theme names on assignment.
    """
    for name in list(app.available_themes):
        app.unregister_theme(name)
    for theme in service.themes.values():
        app.register_theme(build_textual_theme(theme))
    app.theme = service.initial_name
