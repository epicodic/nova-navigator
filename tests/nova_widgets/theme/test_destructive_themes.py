"""The ten shipped themes set the destructive keys as designed (ACT19, DEC-106, DEC-107)."""

from __future__ import annotations

import re
import tomllib

import pytest

from nova_widgets.theme import SHIPPED_ORDER, load_themes, shipped_themes_dir
from nova_widgets.theme.derive import derived_variables
from nova_widgets.theme.wcag import contrast_ratio
from tests.nova_widgets.theme.destructive_expected import EXPECTED, NOVA_THEMES
from tests.nova_widgets.theme.key_sets import BUTTON_SUFFIXES, DESTRUCTIVE_KEYS

THEMES = load_themes([shipped_themes_dir()]).themes
NON_NOVA = [name for name in SHIPPED_ORDER if name not in NOVA_THEMES]
KEY_OF = {
    "box": "destructive-box",
    "frame": "destructive-frame",
    "title": "destructive-title",
    "text": "on-destructive-box",
    "button": "destructive-button",
    "on_button": "on-destructive-button",
    "focus": "destructive-button-focus",
    "on_focus": "on-destructive-button-focus",
}


def _ratio(first: str, second: str) -> float:
    return contrast_ratio(_rgb(first), _rgb(second))


def _rgb(value: str) -> tuple[int, int, int]:
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def _variables(name: str) -> dict[str, str]:
    return derived_variables(THEMES[name].ui)


def _without_keys(name: str) -> dict[str, str]:
    return {key: value for key, value in THEMES[name].ui.items() if key not in DESTRUCTIVE_KEYS}


def test_every_theme_has_a_row() -> None:
    assert set(EXPECTED) == set(SHIPPED_ORDER)


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_the_keys_equal_the_table(name: str) -> None:
    expected = EXPECTED[name]
    ui = THEMES[name].ui
    for field, key in KEY_OF.items():
        want = getattr(expected, field)
        if want is None:
            assert key not in ui, key
        else:
            assert ui[key].upper() == want, key


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_the_variables_equal_the_table(name: str) -> None:
    expected = EXPECTED[name]
    variables = _variables(name)
    for prefix in ("destructive-", "destructive-response-"):
        assert variables[f"{prefix}box"].upper() == expected.box
        assert variables[f"{prefix}title"].upper() == expected.title
    assert variables["on-destructive-box"].upper() == expected.text
    assert variables["on-destructive-response-box"].upper() == expected.text
    if expected.frame is not None:
        assert variables["destructive-frame"].upper() == variables["destructive-response-frame"].upper() == expected.frame
    for suffix in BUTTON_SUFFIXES:
        if expected.button is not None:
            assert variables[f"destructive-button-fill{suffix}"].upper() == expected.button
            assert variables[f"destructive-button-edge{suffix}"].upper() == expected.button
            assert variables[f"destructive-button-label{suffix}"].upper() == expected.on_button
            assert variables[f"destructive-button-focus-fill{suffix}"].upper() == expected.focus
            assert variables[f"destructive-button-focus-edge{suffix}"].upper() == expected.focus
            assert variables[f"destructive-button-focus-label{suffix}"].upper() == expected.on_focus
        else:
            assert variables[f"destructive-button-fill{suffix}"] == variables[f"dialog-button-fill{suffix}"]
            assert variables[f"destructive-button-focus-fill{suffix}"] == variables[f"dialog-button-focus-fill{suffix}"]


@pytest.mark.parametrize("name", NOVA_THEMES)
def test_nova_frame_is_todays_response_frame(name: str) -> None:
    variables = _variables(name)
    assert variables["destructive-frame"] == variables["destructive-response-frame"] == variables["response-frame"]


@pytest.mark.parametrize("name", NOVA_THEMES)
def test_nova_response_family_equals_todays_values(name: str) -> None:
    ui = _without_keys(name)
    today = derived_variables(ui)
    now = _variables(name)
    for destructive, response in (
        ("destructive-response-box", "response-background"),
        ("on-destructive-response-box", "on-response-background"),
        ("destructive-response-frame", "response-frame"),
        ("destructive-response-title", "response-title"),
    ):
        assert now[destructive] == today[response], destructive
    assert {key: value for key, value in now.items() if "destructive" not in key} == {key: value for key, value in today.items() if "destructive" not in key}


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_text_on_fill_is_readable(name: str) -> None:
    variables = _variables(name)
    assert _ratio(variables["on-destructive-box"], variables["destructive-box"]) >= 3.0
    assert _ratio(variables["on-destructive-response-box"], variables["destructive-response-box"]) >= 3.0


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_title_differs_from_fill(name: str) -> None:
    variables = _variables(name)
    assert variables["destructive-title"].upper() != variables["destructive-box"].upper()
    assert variables["destructive-response-title"].upper() != variables["destructive-response-box"].upper()


@pytest.mark.parametrize("name", NON_NOVA)
def test_buttons_are_told_apart(name: str) -> None:
    variables = _variables(name)
    box = variables["destructive-box"].upper()
    for suffix in BUTTON_SUFFIXES:
        fill = variables[f"destructive-button-fill{suffix}"].upper()
        focus = variables[f"destructive-button-focus-fill{suffix}"].upper()
        assert focus != fill  # focus is told by the fill
        assert focus != box
        if name != "mc-classic":  # mc draws an unfocused button as plain text on the box ([error] _default_)
            assert fill != box


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_keys_removed_give_todays_variables(name: str) -> None:
    variables = derived_variables(_without_keys(name))
    assert variables["destructive-box"] == variables["dialog"]
    assert variables["destructive-response-box"] == variables["response-background"]
    assert variables["destructive-button-fill"] == variables["dialog-button-fill"]


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_other_variables_are_unchanged_by_the_keys(name: str) -> None:
    now = _variables(name)
    today = derived_variables(_without_keys(name))
    assert {key: value for key, value in now.items() if "destructive" not in key} == {key: value for key, value in today.items() if "destructive" not in key}


def _lines(name: str) -> dict[str, str]:
    """Map every ``[ui]`` key of the TOML to its whole line (the value and the trailing comment)."""
    lines: dict[str, str] = {}
    in_ui = False
    for line in shipped_themes_dir().joinpath(f"{name}.toml").read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            in_ui = line.strip() == "[ui]"
        elif in_ui and (match := re.match(r"([a-z-]+)\s*=", line)):
            lines[match.group(1)] = line
    return lines


def _comment(line: str) -> str:
    """The trailing comment of a ``key = "value"  # comment`` line (empty without one)."""
    return line.partition('"  # ')[2]


@pytest.mark.parametrize("name", NON_NOVA)
def test_every_destructive_key_has_a_source_comment(name: str) -> None:
    lines = _lines(name)
    for field, key in KEY_OF.items():
        if getattr(EXPECTED[name], field) is not None:
            assert _comment(lines[key]).strip(), f"{name}: {key} has no source comment"


@pytest.mark.parametrize("name", NON_NOVA)
def test_the_fill_comment_names_a_file_key(name: str) -> None:
    comment = _comment(_lines(name)["destructive-box"])
    assert re.search(r"(default\.ini|\.json|\.colors|ForegroundNegative|`invalid`)", comment), comment


@pytest.mark.parametrize("name", NON_NOVA)
def test_the_error_key_has_a_source_comment(name: str) -> None:
    assert _comment(_lines(name)["error"]).strip(), f"{name}: the error key has no source comment"


@pytest.mark.parametrize("name", NOVA_THEMES)
def test_nova_reds_are_marked_no_original(name: str) -> None:
    assert "no original" in _comment(_lines(name)["destructive-box"])


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_toml_parses_with_the_keys_in_ui(name: str) -> None:
    data = tomllib.loads(shipped_themes_dir().joinpath(f"{name}.toml").read_text(encoding="utf-8"))
    assert set(data["ui"]) >= {key for field, key in KEY_OF.items() if getattr(EXPECTED[name], field) is not None}
