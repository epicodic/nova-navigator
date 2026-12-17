"""The dialog roles of nova-dark resolve to the foreground colour the Nova dark identity is built on (ACT18, C6, DEC-97).

``on-dialog`` is the text colour of a dialog: it equals ``foreground``, so a dialog title drawn in it is visible on a
dialog fill. The reference is the nova-dark template (``nova-dark.toml``) and the derived table
(``nova_derived_expected.py``), both ``#E0E0E0``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from nova_widgets.theme import load_themes, shipped_themes_dir, theme_variables
from nova_widgets.theme.derive import derived_variables
from tests.nova_widgets.theme.nova_derived_expected import NOVA_DERIVED


def nova_dark_ui() -> dict[str, str]:
    return dict(load_themes([shipped_themes_dir()]).themes["nova-dark"].ui)


def test_on_dialog_equals_nova_dark_foreground() -> None:
    theme = load_themes([shipped_themes_dir()]).themes["nova-dark"]
    variables = {**theme.ui, **theme_variables(theme)}
    assert variables["on-dialog"] == variables["foreground"] == "#E0E0E0"


# --- ACT18 task 2: focus by fill, not by ring (C1, C2, C8) ---

RING_BUTTON_THEMES = ("breeze-dark", "breeze-classic", "oxygen", "oxygen-dark", "nord", "solarized-dark", "solarized-light")
RING_THEMES = ("breeze-dark", "breeze-classic", "oxygen", "oxygen-dark", "mc-classic")  # the themes that set `focus-ring`


def _variables(name: str) -> dict[str, str]:
    """Return the resolved variables of a shipped theme as ``test_original_roles`` does: ``[ui]`` keys plus the derived ones."""
    theme = load_themes([shipped_themes_dir()]).themes[name]
    return {**theme.ui, **theme_variables(theme)}


@pytest.mark.parametrize("theme", RING_BUTTON_THEMES)
@pytest.mark.parametrize("role", ["", "-primary", "-success", "-warning", "-error"])
def test_focused_dialog_button_edge_equals_fill(theme: str, role: str) -> None:
    variables = _variables(theme)
    assert variables[f"dialog-button-focus-edge{role}"] == variables[f"dialog-button-focus-fill{role}"]


@pytest.mark.parametrize("theme", RING_BUTTON_THEMES)
def test_focused_dialog_button_fill_is_the_ring_colour(theme: str) -> None:
    variables = _variables(theme)
    assert variables["dialog-button-focus-fill"].upper() == variables["dialog-button-ring"].upper()


@pytest.mark.parametrize("theme", RING_THEMES)
def test_focus_ring_theme_input_focus_is_fill_not_ring(theme: str) -> None:
    variables = _variables(theme)
    assert variables["focus-edge"] == variables["focus-fill"]


def test_mc_classic_focus_fill_is_the_field_itself() -> None:
    variables = _variables("mc-classic")  # mc input does not change fill on focus (alpha 0)
    assert variables["focus-fill"] == variables["input"].upper()


@pytest.mark.parametrize("theme", ["breeze-dark", "breeze-classic", "oxygen", "oxygen-dark"])
def test_focus_fill_is_a_tint_of_the_ring_not_the_bare_ring(theme: str) -> None:
    variables = _variables(theme)
    assert variables["focus-fill"] != variables["focus-ring"].upper()
    assert variables["focus-fill"] != variables["input"].upper()


def test_focus_fill_is_the_ring_at_alpha_over_the_field() -> None:
    ui = {**nova_dark_ui(), "input": "#000000", "focus-ring": "#FFFFFF", "focus-fill-alpha": "40"}
    variables = derived_variables(ui)
    assert variables["focus-fill"] == "#666666"
    assert variables["input-focus-tint"] == "#FFFFFF 40%"


def test_focus_fill_alpha_defaults_to_the_nova_quarter() -> None:
    variables = derived_variables({**nova_dark_ui(), "input": "#000000", "focus-ring": "#FFFFFF"})
    assert variables["input-focus-tint"] == "#FFFFFF 25%"


def test_on_dialog_button_ring_is_the_label_of_a_focused_button() -> None:
    ui = {**nova_dark_ui(), "dialog-button-ring": "#112233", "on-dialog-button-ring": "#ABCDEF"}
    variables = derived_variables(ui)
    assert variables["dialog-button-focus-label"] == "#ABCDEF"
    assert variables["dialog-button-focus-fill"] == "#112233"


def test_focused_button_label_is_auto_contrast_without_on_dialog_button_ring() -> None:
    variables = derived_variables({**nova_dark_ui(), "dialog-button-ring": "#FFFFFF"})
    assert variables["dialog-button-focus-label"] != "#FFFFFF"


def test_user_theme_keeps_old_keys_working(tmp_path: Path) -> None:
    text = (shipped_themes_dir() / "nova-dark.toml").read_text(encoding="utf-8")
    text = text.replace("[ui]\n", '[ui]\nfocus-ring = "#3DAEE9"\ndialog-button-ring = "#3DAEE9"\n', 1)
    (tmp_path / "mine.toml").write_text(text, encoding="utf-8")
    result = load_themes([shipped_themes_dir(), tmp_path])
    assert result.errors == []
    assert result.themes["mine"].ui["focus-ring"] == "#3DAEE9"


def test_nova_dark_focus_unchanged() -> None:
    expected = NOVA_DERIVED["nova-dark"]
    variables = _variables("nova-dark")
    names = [name for name in expected if name.startswith("dialog-button-focus") or name in ("focus-fill", "focus-edge", "focus-frame", "input-focus-tint")]
    assert names
    assert {name: variables[name] for name in names} == {name: expected[name] for name in names}
