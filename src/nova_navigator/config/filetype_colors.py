"""Resolution of theme color names in file-type config entries."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping

from textual.color import Color, ColorParseError

_REFERENCE = re.compile(r"^\$[A-Za-z][A-Za-z0-9_-]*$")
_DEFAULT_VARIABLE = "ft-default"


def _lookup(variables: Mapping[str, str], *names: str) -> str | None:
    for name in names:
        value = variables.get(name)
        if value is None:
            continue
        try:
            return Color.parse(value).hex6.lower()
        except ColorParseError:
            continue
    return None


class FileTypeColorResolver:
    """Resolves `color` / `background_color` specs of file-type sections.

    A spec starting with `$` names a theme color: the variable `ft-<name>` is tried first, then `<name>`.
    Every other spec is returned unchanged.
    Unknown names fall back to the theme's `ft-default` color and are queued once per section and spec.
    """

    def __init__(self) -> None:
        self._cache: dict[tuple[str, str], tuple[str | None, bool]] = {}
        self._reported: set[tuple[str, str]] = set()
        self._notices: list[str] = []

    def resolve(
        self,
        section_name: str,
        spec: str | None,
        theme_name: str,
        variables: Callable[[], Mapping[str, str]],
    ) -> str | None:
        """Return the color string for *spec*; *variables* is called only on a cache miss."""
        if spec is None or not spec.startswith("$"):
            return spec
        key = (theme_name, spec)
        cached = self._cache.get(key)
        if cached is None:
            cached = self._compute(spec, variables())
            self._cache[key] = cached
        color, known = cached
        if not known:
            self._report(section_name, spec)
        return color

    def drain_notices(self) -> list[str]:
        """Return and clear the queued notification messages."""
        if not self._notices:
            return []
        notices, self._notices = self._notices, []
        return notices

    @staticmethod
    def _compute(spec: str, variables: Mapping[str, str]) -> tuple[str | None, bool]:
        if _REFERENCE.match(spec):
            name = spec[1:]
            color = _lookup(variables, f"ft-{name}", name)
            if color is not None:
                return color, True
        return _lookup(variables, _DEFAULT_VARIABLE), False

    def _report(self, section_name: str, spec: str) -> None:
        key = (section_name, spec)
        if key in self._reported:
            return
        self._reported.add(key)
        reason = "using the default file color."
        self._notices.append(f'Unknown theme color "{spec}" in filetypes section [{section_name}]; {reason}')
