"""Helpers for app theme watchers registered with Textual's ``watch``."""

from textual.dom import DOMNode


def stop_watching_app_theme(owner: DOMNode) -> None:
    """Remove the app theme watcher that ``owner`` registered with ``watch``.

    Textual keeps such a watcher on the App and prunes it only on the next theme change,
    so a closed dialog would stay referenced until then.
    """
    # Textual's watcher registry is private: if its shape changes, skip the cleanup instead of raising on close.
    watchers: object = getattr(owner.app, "__watchers", None)
    if not isinstance(watchers, dict):
        return
    theme_watchers: object = watchers.get("theme")
    if not isinstance(theme_watchers, list):
        return
    theme_watchers[:] = [(node, callback) for node, callback in theme_watchers if node is not owner]
