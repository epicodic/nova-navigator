"""REQ-9: the navigator has no syntax-theme selection of its own."""

import inspect
import re
from pathlib import Path

from nova_editor.screen import EditorScreen

NAVIGATOR_SRC = Path(__file__).resolve().parents[2] / "src" / "nova_navigator"
FORBIDDEN = re.compile(r"(syntax|editor)[ _-]?theme", re.IGNORECASE)


def test_editor_screen_has_no_theme_parameter() -> None:
    assert "theme" not in inspect.signature(EditorScreen.__init__).parameters


def test_navigator_source_has_no_syntax_or_editor_theme_selection() -> None:
    hits = [
        f"{path.relative_to(NAVIGATOR_SRC)}:{number}: {line.strip()}"
        for path in NAVIGATOR_SRC.rglob("*.py")
        for number, line in enumerate(path.read_text().splitlines(), start=1)
        if FORBIDDEN.search(line)
    ]
    assert hits == []
