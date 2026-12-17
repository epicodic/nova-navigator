"""Scan the project's CSS for colour-bearing declarations (test helper of the contrast cross-check)."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

SRC = Path(__file__).resolve().parents[3] / "src"
PACKAGES = ("nova_navigator", "nova_widgets", "nova_editor")
_SIDES = r"(?:-(?:top|right|bottom|left))?"
COLOUR_PROPERTY = re.compile(
    r"^(?:color|background|background-tint|tint|opacity|text-opacity"
    rf"|border{_SIDES}|border-(?:title|subtitle)-(?:color|background)|outline{_SIDES}"
    r"|scrollbar-(?!size).+|link-(?:color|background).*)$",
)


def scan_declarations(css: str) -> Iterator[tuple[str, str, str]]:
    """Yield (flattened selector, property, value as written) for every declaration, flattening nesting like Textual.

    Args:
        css: Textual CSS source.

    Yields:
        Tuples of selector, property name and the value text as written.
    """
    text = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    text = re.sub(r"^\s*# .*$", "", text, flags=re.MULTILINE)  # line comments used in nn.tcss (`# ` followed by a space)
    stack: list[list[str]] = [[""]]
    buffer: list[str] = []
    for char in text:
        if char == "{":
            selector = "".join(buffer).strip()
            buffer.clear()
            nested: list[str] = []
            for part in (piece.strip() for piece in selector.split(",")):
                nested.extend(part.replace("&", parent) if "&" in part else f"{parent} {part}".strip() for parent in stack[-1])
            stack.append(nested)
        elif char in ";}":
            declaration = "".join(buffer).strip()
            buffer.clear()
            if declaration and ":" in declaration:
                name, _, value = declaration.partition(":")
                for selector in stack[-1]:
                    yield selector, name.strip(), " ".join(value.split())
            if char == "}" and len(stack) > 1:
                stack.pop()
        else:
            buffer.append(char)


def colour_declarations(css: str) -> Iterator[tuple[str, str, str]]:
    """Yield only the declarations that carry a colour (see the contrast plan, D7).

    Args:
        css: Textual CSS source.

    Yields:
        Tuples of selector, property name and value text for colour-bearing declarations.
    """
    for selector, name, value in scan_declarations(css):
        if COLOUR_PROPERTY.match(name) or (name == "text-style" and re.search(r"\bdim\b", value)):
            yield selector, name, value


def _default_css_ids(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    relative = path.relative_to(SRC).as_posix()
    ids: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for statement in node.body:
            value: ast.expr | None = None
            if isinstance(statement, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "DEFAULT_CSS" for t in statement.targets):
                value = statement.value
            if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name) and statement.target.id == "DEFAULT_CSS":
                value = statement.value
            if value is None:
                continue
            css = "\n".join(c.value for c in ast.walk(value) if isinstance(c, ast.Constant) and isinstance(c.value, str))
            ids.extend(f"{relative}:{node.name}|{sel}|{prop}|{val}" for sel, prop, val in colour_declarations(css))
    return ids


def collect_rule_ids() -> list[str]:
    """Return the ids ``<source>|<selector>|<property>|<value>`` of every colour declaration, sorted and unique.

    Returns:
        Sorted unique rule ids from ``nn.tcss``, ``textual_widgets.tcss`` and every ``DEFAULT_CSS`` of the three packages.
    """
    ids = [
        f"{label}|{sel}|{prop}|{val}"
        for label, path in (("nn.tcss", SRC / "nova_navigator" / "nn.tcss"), ("textual_widgets.tcss", SRC / "nova_widgets" / "theme" / "textual_widgets.tcss"))
        for sel, prop, val in colour_declarations(path.read_text(encoding="utf-8"))
    ]
    for package in PACKAGES:
        for path in sorted((SRC / package).rglob("*.py")):
            ids.extend(_default_css_ids(path))
    return sorted(set(ids))
