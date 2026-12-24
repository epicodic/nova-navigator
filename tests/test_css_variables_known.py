"""Every ``$variable`` that the stylesheets and ``DEFAULT_CSS`` strings use is known to a plain host (ACT11, DEC-41 ruling 5)."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

from textual.app import App

from nova_widgets.theme import variable_defaults

SRC = Path(__file__).parent.parent / "src"
VARIABLE = re.compile(r"\$([a-z][a-z0-9-]*)")


def _default_css(path: Path) -> Iterator[str]:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.ClassDef):
            continue
        for statement in node.body:
            if isinstance(statement, ast.Assign):
                names = [target.id for target in statement.targets if isinstance(target, ast.Name)]
            elif isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
                names = [statement.target.id]
            else:
                continue
            value = statement.value
            if "DEFAULT_CSS" in names and isinstance(value, ast.Constant):
                yield str(value.value)


def _used_variables() -> set[str]:
    names: set[str] = set()
    for tcss in SRC.rglob("*.tcss"):
        names.update(VARIABLE.findall(tcss.read_text(encoding="utf-8")))
    for py in SRC.rglob("*.py"):
        for css in _default_css(py):
            names.update(VARIABLE.findall(css))
    return names


def test_every_css_variable_is_defined_by_textual_or_by_the_nova_defaults() -> None:
    known = set(App().get_css_variables()) | set(variable_defaults())
    unknown = sorted(_used_variables() - known)
    assert unknown == [], f"variables a plain host cannot resolve: {unknown}"
