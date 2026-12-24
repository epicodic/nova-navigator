"""Textual glue: make the Nova themes the only themes of the navigator and activate the initial one."""

from textual.app import App

from nova_navigator.themes.service import ThemeService
from nova_widgets.theme import install_themes as install_nova_themes


def install_themes(app: App[None], service: ThemeService) -> None:
    """Replace Textual's built-in themes by the service's Nova themes and activate the initial one.

    Args:
        app: The navigator application; call it right after ``App.__init__``.
        service: The loaded theme service supplying the themes and the initial theme name.
    """
    install_nova_themes(app, service.themes, service.initial_name)
