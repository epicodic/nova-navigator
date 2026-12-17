"""The optional ``focus-fill-alpha`` key: a percentage 0..100 like ``pane-focus-tint``; anything else is a load error."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from nova_widgets.theme import load_themes

Complete = Callable[..., dict[str, dict[str, str]]]
Render = Callable[..., str]


def _load(tmp_path: Path, complete: Complete, render: Render, line: str) -> tuple[list[str], dict[str, str]]:
    text = render(complete()).replace("[ui]\n", f"[ui]\n{line}\n", 1)
    (tmp_path / "t.toml").write_text(text, encoding="utf-8")
    result = load_themes([tmp_path])
    return [str(error) for error in result.errors], result.themes["t"].ui if "t" in result.themes else {}


@pytest.mark.parametrize(("line", "stored"), [("focus-fill-alpha = 0", "0"), ("focus-fill-alpha = 100", "100"), ("focus-fill-alpha = 33.5", "33.5"), ("focus-fill-alpha = 60.0", "60")])
def test_valid_values_load(tmp_path: Path, complete: Complete, render: Render, line: str, stored: str) -> None:
    errors, ui = _load(tmp_path, complete, render, line)
    assert errors == []
    assert ui["focus-fill-alpha"] == stored


_INVALID = [
    "focus-fill-alpha = -1", "focus-fill-alpha = 100.5", "focus-fill-alpha = 101", "focus-fill-alpha = true", 'focus-fill-alpha = "60"',
    'focus-fill-alpha = "#FFFFFF"', "focus-fill-alpha = nan", "focus-fill-alpha = inf",
]  # fmt: skip


@pytest.mark.parametrize("line", _INVALID)
def test_values_outside_0_to_100_or_not_numeric_are_rejected(tmp_path: Path, complete: Complete, render: Render, line: str) -> None:
    errors, _ = _load(tmp_path, complete, render, line)
    assert len(errors) == 1
    assert "focus-fill-alpha" in errors[0]
    assert "percentage" in errors[0]
