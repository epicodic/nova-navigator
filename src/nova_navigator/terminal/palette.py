"""Terminal color palette taken from the active theme."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from nova_widgets.theme import terminal_variable, variable_defaults

_NORMAL = ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")
_HEX6 = re.compile(r"[0-9a-fA-F]{6}")

#: pyte color name -> `[terminal]` theme key. pyte calls yellow "brown".
PYTE_COLOR_KEYS: dict[str, str] = {
    **{name: name for name in _NORMAL},
    **{f"bright{name}": f"bright-{name}" for name in _NORMAL},
    "brown": "yellow",
    "brightbrown": "bright-yellow",
    "bfightmagenta": "bright-magenta",  # typo in pyte's BG_AIXTERM[105]
}
_COLOR_KEYS = (*_NORMAL, *(f"bright-{name}" for name in _NORMAL))


@dataclass(frozen=True)
class TerminalPalette:
    """The 16 ANSI colors plus default foreground and background of one theme."""

    foreground: str
    background: str
    named: Mapping[str, str]

    @classmethod
    def from_variables(cls, variables: Mapping[str, str]) -> "TerminalPalette":
        """Build a palette from CSS variables; a missing `term-*` key falls back to nova-dark."""
        defaults = variable_defaults()

        def get(key: str) -> str:
            variable = terminal_variable(key)
            return variables.get(variable) or defaults[variable]

        return cls(
            foreground=get("foreground"),
            background=get("background"),
            named={key: get(key) for key in _COLOR_KEYS},
        )

    def resolve(self, name: str, *, background: bool) -> str:
        """Return the color string for a pyte color name.

        Named and default colors come from the theme; 256-color and truecolor hex values (pyte reports
        them as six hex digits) are returned as `#rrggbb` unchanged; anything else is returned as is.
        """
        if name == "default":
            return self.background if background else self.foreground
        key = PYTE_COLOR_KEYS.get(name)
        if key is not None:
            return self.named[key]
        if _HEX6.fullmatch(name):
            return f"#{name}"
        return name
