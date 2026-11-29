"""Textual-free theme service: loads shipped and user themes and decides which one starts."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Literal

from textual.color import ColorParseError

from nova_navigator.themes.contrast_pairs import PAIRS
from nova_widgets.theme import (
    FALLBACK_THEME,
    ResolvedTheme,
    ThemeError,
    load_themes,
    ordered_theme_names,
    shipped_themes_dir,
)
from nova_widgets.theme.contrast import Pair, check_theme

_DIRECTORY_ERROR_PREFIX = "cannot read theme directory"


@dataclass(frozen=True)
class ThemeNotice:
    """One user-visible message produced while loading themes."""

    title: str
    message: str
    severity: Literal["information", "warning", "error"]


class ThemeService:
    """Loads the shipped themes and the user theme directory and picks the theme to start with.

    The service never writes settings: an unavailable saved theme only changes ``initial_name``.
    """

    FALLBACK = FALLBACK_THEME

    def __init__(self, user_dir: Path, saved_name: str, *, pairs: Sequence[Pair] = PAIRS) -> None:
        """Load all themes.

        Args:
            user_dir: Directory with user ``*.toml`` themes; a missing directory is not an error.
            saved_name: The theme name saved in settings (may be empty or unknown).
            pairs: Contrast pair table checked for user themes (injected by tests).

        Raises:
            RuntimeError: ``nova-dark`` could not be loaded (a packaging fault, not a user error).
        """
        sources: list[Traversable | Path] = [shipped_themes_dir()]
        if user_dir.exists():
            sources.append(user_dir)
        result = load_themes(sources)
        if self.FALLBACK not in result.themes:
            details = "; ".join(str(error) for error in result.errors)
            raise RuntimeError(f"Shipped theme {self.FALLBACK!r} could not be loaded: {details}")
        self._themes = result.themes
        saved = saved_name.strip()
        self._initial_name = saved if saved in self._themes else self.FALLBACK
        self._notices = self._file_notices(result.errors)
        try:
            self._notices += self._contrast_notices(result.themes, pairs)
        except Exception:
            logging.getLogger(__name__).exception("contrast step failed; starting without contrast notices")
        if saved and saved not in self._themes:
            self._notices.append(
                ThemeNotice(
                    title="Theme not available",
                    message=f"Theme '{saved}' was not found; using {self.FALLBACK}. The saved setting is unchanged.",
                    severity="warning",
                )
            )

    @staticmethod
    def _file_notices(errors: list[ThemeError]) -> list[ThemeNotice]:
        """One notice per source file (or directory), errors listed one per line."""
        by_source: dict[str, list[ThemeError]] = {}
        for error in errors:
            by_source.setdefault(error.source, []).append(error)
        notices: list[ThemeNotice] = []
        for source, source_errors in by_source.items():
            prefix = f"{source}: "
            lines = [str(error).removeprefix(prefix) for error in source_errors]
            is_directory = any(error.message.startswith(_DIRECTORY_ERROR_PREFIX) for error in source_errors)
            notices.append(
                ThemeNotice(
                    title="Theme directory not readable" if is_directory else "Theme file skipped",
                    message="\n".join([source, *lines]),
                    severity="warning",
                )
            )
        return notices

    @staticmethod
    def _contrast_notices(themes: dict[str, ResolvedTheme], pairs: Sequence[Pair]) -> list[ThemeNotice]:
        """One warning per user theme (new name, or differing from the shipped theme of that name) with low-contrast pairs."""
        shipped = load_themes([shipped_themes_dir()]).themes
        notices: list[ThemeNotice] = []
        for name, theme in themes.items():
            if shipped.get(name) == theme:
                continue
            try:
                count = len(check_theme(theme, pairs).findings)
            except (KeyError, ValueError, ColorParseError):
                logging.getLogger(__name__).exception("contrast check failed for theme %r", name)
                continue
            if count:
                message = f"Theme '{name}' has {count} low-contrast color pairs. Run: nn --check-themes {name}"
                notices.append(ThemeNotice(title="Theme contrast", message=message, severity="warning"))
        return notices

    @property
    def themes(self) -> dict[str, ResolvedTheme]:
        """All selectable themes by name (shipped, with user overrides applied, plus user themes)."""
        return dict(self._themes)

    @property
    def names(self) -> list[str]:
        """Theme names in picker order: shipped ones first, then the remaining names sorted."""
        return ordered_theme_names(self._themes)

    @property
    def initial_name(self) -> str:
        """The saved theme if available, else ``nova-dark``."""
        return self._initial_name

    @property
    def notices(self) -> list[ThemeNotice]:
        """Messages to show after start-up (file errors first, then the fallback notice)."""
        return list(self._notices)

    def is_available(self, name: str) -> bool:
        """Whether ``name`` (surrounding whitespace ignored) is a selectable theme."""
        return name.strip() in self._themes
