"""The destructive dialog keys (DEC-106): eight optional ``[ui]`` keys and the variables derived from them.

With no key set every variable equals the variable the dialog draws today (``$dialog*`` for Delete, ``$response-*`` for the response dialog,
``$dialog-button-*`` for the buttons); a key replaces both families.
The error box variables are not touched; a snapshot pins them for all ten themes.
"""

from __future__ import annotations

import pytest

from nova_widgets.theme import SHIPPED_ORDER, load_themes, schema, shipped_themes_dir
from nova_widgets.theme.derive import derived_variables
from tests.nova_widgets.theme.key_sets import BUTTON_SUFFIXES, DESTRUCTIVE_KEYS

THEMES = load_themes([shipped_themes_dir()]).themes

BOX_DEFAULTS = {  # destructive variable -> the variable the dialog draws today
    "destructive-box": "dialog",
    "on-destructive-box": "on-dialog",
    "destructive-frame": "dialog-border",
    "destructive-title": "dialog-title",
    "destructive-response-box": "response-background",
    "on-destructive-response-box": "on-response-background",
    "destructive-response-frame": "response-frame",
    "destructive-response-title": "response-title",
}
BUTTON_DEFAULTS = {  # destructive part -> dialog part
    "fill": "fill",
    "label": "label",
    "label-disabled": "label-disabled",
    "edge": "edge",
    "focus-fill": "focus-fill",
    "focus-label": "focus-label",
    "focus-edge": "focus-edge",
}

ERROR_BOX_SNAPSHOT: dict[str, dict[str, str]] = {  # the values at 3c90ad6, before the destructive keys
    "nova-dark": {"error-box": "#780028", "on-error-box": "#E0E0E0", "dialog-error-frame": "#FEA62B", "error-box-title": "#E0E0E0", "response-title": "#E0E0E0", "response-frame": "#FEA62B"},
    "nova-light": {"error-box": "#650008", "on-error-box": "#F5F5F5", "dialog-error-frame": "#995B00", "error-box-title": "#F5F5F5", "response-title": "#EDDDE1", "response-frame": "#995B00"},
    "mc-classic": {"error-box": "#ED1515", "on-error-box": "#FFFFFF", "dialog-error-frame": "#FFFFFF", "error-box-title": "#FDBC4B", "response-title": "#FDBC4B", "response-frame": "#FFFFFF"},
    "nord": {"error-box": "#BF616A", "on-error-box": "#2E3440", "dialog-error-frame": "#BF616A", "error-box-title": "#2E3440", "response-title": "#F6EAEB", "response-frame": "#BF616A"},
    "breeze-dark": {"error-box": "#202326", "on-error-box": "#FCFCFC", "dialog-error-frame": "#DA4453", "error-box-title": "#FCFCFC", "response-title": "#FCFCFC", "response-frame": "#DA4453"},
    "breeze-classic": {"error-box": "#EFF0F1", "on-error-box": "#232627", "dialog-error-frame": "#DA4453", "error-box-title": "#232627", "response-title": "#232627", "response-frame": "#DA4453"},
    "oxygen": {"error-box": "#D6D2D0", "on-error-box": "#221F1E", "dialog-error-frame": "#BF0303", "error-box-title": "#221F1E", "response-title": "#1F1C1B", "response-frame": "#BF0303"},
    "oxygen-dark": {"error-box": "#262423", "on-error-box": "#FFE8DF", "dialog-error-frame": "#BF0303", "error-box-title": "#FFE8DF", "response-title": "#FFE8DF", "response-frame": "#BF0303"},
    "solarized-dark": {"error-box": "#571B26", "on-error-box": "#FFEAEA", "dialog-error-frame": "#A92049", "error-box-title": "#FFEAEA", "response-title": "#E9E1E2", "response-frame": "#A92049"},
    "solarized-light": {"error-box": "#EEE8D5", "on-error-box": "#586E75", "dialog-error-frame": "#DC322F", "error-box-title": "#586E75", "response-title": "#586E75", "response-frame": "#DC322F"},
}  # fmt: skip


def _without_keys(name: str) -> dict[str, str]:
    return {key: value for key, value in THEMES[name].ui.items() if key not in DESTRUCTIVE_KEYS}


def test_eight_optional_keys_in_order() -> None:
    assert schema.UI_OPTIONAL_KEYS[-8:] == DESTRUCTIVE_KEYS
    assert not set(DESTRUCTIVE_KEYS) & set(schema.UI_PERCENT_KEYS)  # colours, not percentages
    assert len(schema.UI_OPTIONAL_KEYS) == 79


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_error_box_variables_are_pinned(name: str) -> None:
    variables = derived_variables(THEMES[name].ui)
    assert {key: variables[key] for key in ERROR_BOX_SNAPSHOT[name]} == ERROR_BOX_SNAPSHOT[name]


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_absent_keys_give_todays_variables(name: str) -> None:
    variables = derived_variables(_without_keys(name))
    for variable, today in BOX_DEFAULTS.items():
        assert variables[variable] == variables[today], variable
    for suffix in BUTTON_SUFFIXES:
        for part, dialog_part in BUTTON_DEFAULTS.items():
            assert variables[f"destructive-button-{part}{suffix}"] == variables[f"dialog-button-{dialog_part}{suffix}"], (part, suffix)


@pytest.mark.parametrize("name", SHIPPED_ORDER)
def test_absent_keys_change_no_existing_variable(name: str) -> None:
    ui = _without_keys(name)
    given = derived_variables({**ui, **dict.fromkeys(DESTRUCTIVE_KEYS, "#123456")})
    today = derived_variables(ui)
    assert {key: value for key, value in given.items() if "destructive" not in key} == {key: value for key, value in today.items() if "destructive" not in key}


@pytest.mark.parametrize(
    ("key", "variables"),
    [
        ("destructive-box", ("destructive-box", "destructive-response-box")),
        ("on-destructive-box", ("on-destructive-box", "on-destructive-response-box")),
        ("destructive-frame", ("destructive-frame", "destructive-response-frame")),
        ("destructive-title", ("destructive-title", "destructive-response-title")),
    ],
)
def test_a_box_key_flows_to_both_families(key: str, variables: tuple[str, str]) -> None:
    result = derived_variables({**_without_keys("nova-dark"), key: "#0A0B0C"})
    assert [result[variable] for variable in variables] == ["#0A0B0C", "#0A0B0C"]


def test_a_box_key_leaves_the_other_variables_at_today() -> None:
    ui = _without_keys("mc-classic")
    result = derived_variables({**ui, "destructive-box": "#0A0B0C"})
    today = derived_variables(ui)
    for variable in BOX_DEFAULTS:
        if variable not in ("destructive-box", "destructive-response-box"):
            assert result[variable] == today[variable], variable


@pytest.mark.parametrize("suffix", BUTTON_SUFFIXES)
def test_button_keys_flow_to_every_role(suffix: str) -> None:
    ui = {**_without_keys("nova-dark"), "destructive-button": "#010203", "on-destructive-button": "#040506"}
    result = derived_variables(ui)
    assert result[f"destructive-button-fill{suffix}"] == "#010203"
    assert result[f"destructive-button-edge{suffix}"] == "#010203"  # the edge is the fill
    assert result[f"destructive-button-label{suffix}"] == "#040506"
    assert result[f"destructive-button-label-disabled{suffix}"] == "auto 50%"  # a set button dims its label, as the dialog keys do
    assert result[f"destructive-button-focus-fill{suffix}"] == result[f"dialog-button-focus-fill{suffix}"]  # the focus keys are separate


@pytest.mark.parametrize("suffix", BUTTON_SUFFIXES)
def test_focus_keys_flow_to_every_role(suffix: str) -> None:
    ui = {**_without_keys("nova-dark"), "destructive-button-focus": "#0A0B0C", "on-destructive-button-focus": "#0D0E0F"}
    result = derived_variables(ui)
    assert result[f"destructive-button-focus-fill{suffix}"] == "#0A0B0C"
    assert result[f"destructive-button-focus-edge{suffix}"] == "#0A0B0C"  # the focused edge is the focus fill
    assert result[f"destructive-button-focus-label{suffix}"] == "#0D0E0F"
    assert result[f"destructive-button-fill{suffix}"] == result[f"dialog-button-fill{suffix}"]  # the unfocused button keeps today's look


def test_the_default_button_follows_the_dialog_button_keys() -> None:
    ui = {**_without_keys("nova-dark"), "dialog-button": "#010203", "on-dialog-button": "#040506"}
    result = derived_variables(ui)
    assert result["destructive-button-fill"] == "#010203"  # the default is today's dialog button, whatever it is
    assert result["destructive-button-label-error"] == result["dialog-button-label-error"]


def test_destructive_keys_never_read_the_error_box_keys() -> None:
    ui = _without_keys("nova-dark")
    plain = derived_variables(ui)
    moved = derived_variables({**ui, "error-box": "#111111", "on-error-box": "#222222", "dialog-error-frame": "#333333", "error-box-title": "#444444"})
    assert {key: value for key, value in moved.items() if "destructive" in key and "response-title" not in key} == {
        key: value for key, value in plain.items() if "destructive" in key and "response-title" not in key
    }


def test_response_title_default_follows_the_error_box_title_as_today() -> None:
    ui = {**_without_keys("nova-dark"), "error-box-title": "#444444"}
    assert derived_variables(ui)["destructive-response-title"] == derived_variables(ui)["response-title"] == "#444444"
