"""Navigator theme integration: discovery, selection and notices for color themes."""

from nova_navigator.themes.install import install_themes
from nova_navigator.themes.service import ThemeNotice, ThemeService

__all__ = ["ThemeNotice", "ThemeService", "install_themes"]
