"""Tests for the shared Textual theme install step."""

from textual.app import App

from nova_widgets.theme import (
    FALLBACK_THEME,
    SHIPPED_ORDER,
    install_themes,
    load_themes,
    ordered_theme_names,
    shipped_themes_dir,
)


def test_ordered_theme_names_puts_shipped_first_then_sorted() -> None:
    names = ["zeta", "nord", "alpha", "nova-dark", "solarized-dark"]
    assert ordered_theme_names(names) == ["nova-dark", "nord", "solarized-dark", "alpha", "zeta"]


def test_shipped_order_has_the_seven_shipped_themes() -> None:
    assert FALLBACK_THEME == "nova-dark"
    assert set(SHIPPED_ORDER) == set(load_themes([shipped_themes_dir()]).themes)
    assert len(SHIPPED_ORDER) == 7


def test_install_themes_replaces_builtins_and_activates_initial() -> None:
    app: App[None] = App()
    themes = load_themes([shipped_themes_dir()]).themes
    install_themes(app, themes, "nord")
    assert set(app.available_themes) == set(themes)
    assert app.theme == "nord"
