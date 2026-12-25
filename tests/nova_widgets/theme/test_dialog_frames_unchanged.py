"""The frames of dialog inputs, selects and lists stay what they were before the button-only key (ACT16, DEC-77).

The values are the derived variables of the shipped themes at ``e6fb85a`` (the ACT15 merge), taken from ``git show e6fb85a:...``.
"""

from __future__ import annotations

import pytest

from nova_widgets.theme import load_themes, shipped_themes_dir
from nova_widgets.theme.derive import derived_variables

_ROLES = ("primary", "success", "warning", "error")
# theme -> (dialog-edge, dialog-field-edge); the frame of input, select, list and dropdown, and of a dialog text field
E6FB85A_FRAMES: dict[str, tuple[str, str]] = {
    "breeze-classic": ("#FCFCFC", "#FCFCFC"),
    "breeze-dark": ("#141618", "#141618"),
    "mc-classic": ("#232627", "#1ABC9C"),
    "nord": ("#2E3440", "#2E3440"),
    "nova-dark": ("#1E1E1E", "#1E1E1E"),
    "nova-light": ("#F5F5F5", "#F5F5F5"),
    "oxygen-dark": ("#1E1D1D", "#1E1D1D"),
    "oxygen": ("#FFFFFF", "#FFFFFF"),
    "solarized-dark": ("#002B36", "#002B36"),
    "solarized-light": ("#FDF6E3", "#FDF6E3"),
}
# the unfocused role button frames of the themes that set no `dialog-button-edge` (their button frames are not touched)
E6FB85A_ROLE_EDGES: dict[str, dict[str, str]] = {
    "nova-dark": {"primary": "#0C304C", "success": "#24452E", "warning": "#593E19", "error": "#441E27"},
    # primary: ACT18 NL1 moved the role to #0178D4 (e6fb85a: #A7BCCB)
    "nova-light": {"primary": "#A7CBE6", "success": "#AEC6B5", "warning": "#CBBDA7", "error": "#D9AFB8"},
}
# ACT18 task 5: the dialog text field edge is the field fill where the original has no frame of its own (design §3.8-3.10: Nord input.border = input.background,
# Solarized edge = fill); the dialog edge of the input, select and list stays as it was
ACT18_FIELD_EDGES: dict[str, str] = {"nord": "#3B4252", "solarized-dark": "#003847", "solarized-light": "#DDD6C1"}
THEMES = load_themes([shipped_themes_dir()]).themes


def test_every_shipped_theme_is_covered() -> None:
    assert set(THEMES) == set(E6FB85A_FRAMES)


@pytest.mark.parametrize("name", sorted(E6FB85A_FRAMES))
def test_input_select_and_list_frames_equal_e6fb85a(name: str) -> None:
    variables = derived_variables(THEMES[name].ui)
    expected_edge, expected_field = E6FB85A_FRAMES[name]
    assert (variables["dialog-edge"].upper(), variables["dialog-field-edge"].upper()) == (expected_edge, ACT18_FIELD_EDGES.get(name, expected_field))


@pytest.mark.parametrize("name", sorted(E6FB85A_ROLE_EDGES))
def test_themes_without_the_button_edge_keep_their_button_frames(name: str) -> None:
    assert "dialog-button-edge" not in THEMES[name].ui
    variables = derived_variables(THEMES[name].ui)
    assert {role: variables[f"dialog-edge-{role}"].upper() for role in _ROLES} == E6FB85A_ROLE_EDGES[name]
    for suffix in ("", *(f"-{role}" for role in _ROLES)):
        assert variables[f"dialog-button-edge{suffix}"] == variables[f"dialog-edge{suffix}"]
