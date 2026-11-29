"""Data model of the theme package."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ResolvedTheme:
    """A complete, validated theme; every color is ``#RRGGBB``."""

    name: str
    dark: bool
    ui: dict[str, str]
    filetype: dict[str, str]
    terminal: dict[str, str]
    syntax: dict[str, str]


@dataclass(frozen=True)
class ThemeError:
    """One problem found while loading a theme file."""

    source: str
    name: str
    section: str | None
    key: str | None
    message: str

    def __str__(self) -> str:
        """Format as ``<source>: [section] key: message`` omitting absent parts."""
        parts = [f"{self.source}: "]
        if self.section is not None:
            parts.append(f"[{self.section}] ")
        if self.key is not None:
            parts.append(f"{self.key}: ")
        parts.append(self.message)
        return "".join(parts)


@dataclass(frozen=True)
class ThemeLoadResult:
    """Valid themes (insertion order: first source first) and all errors found."""

    themes: dict[str, ResolvedTheme] = field(default_factory=dict)
    errors: list[ThemeError] = field(default_factory=list)
