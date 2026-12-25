"""Fixtures that build theme TOML text from the schema."""

from collections.abc import Callable

import pytest

from nova_widgets.theme.schema import FILETYPE_KEYS, SYNTAX_KEYS, TERMINAL_KEYS, UI_REQUIRED_KEYS

Sections = dict[str, dict[str, str]]


def _complete(color: str = "#102030") -> Sections:
    return {
        "ui": dict.fromkeys(UI_REQUIRED_KEYS, color),
        "filetype": dict.fromkeys(FILETYPE_KEYS, color),
        "terminal": dict.fromkeys(TERMINAL_KEYS, color),
        "syntax": dict.fromkeys(SYNTAX_KEYS, color),
    }


def _render(sections: Sections, *, base: str | None = None, dark: bool | None = True) -> str:
    lines: list[str] = []
    if base is not None:
        lines.append(f'base = "{base}"')
    if dark is not None:
        lines.append(f"dark = {'true' if dark else 'false'}")
    for section, table in sections.items():
        lines.append(f"[{section}]")
        lines.extend(f'{key} = "{value}"' for key, value in table.items())
    return "\n".join(lines) + "\n"


@pytest.fixture
def complete() -> Callable[..., Sections]:
    """Factory for a complete set of sections, every color the same."""
    return _complete


@pytest.fixture
def render() -> Callable[..., str]:
    """Render sections (plus optional base/dark) to TOML text."""
    return _render
