"""The role-candidate table of the palette themes lists only published palette colours of real theme keys."""

from __future__ import annotations

import re
import tomllib

import pytest

from nova_navigator.themes.contrast_pairs import PAIRS
from nova_navigator.themes.state_pairs import STATE_PAIRS
from nova_widgets.theme import load_themes, shipped_themes_dir
from nova_widgets.theme.contrast import check_theme
from nova_widgets.theme.schema import (
    FILETYPE_KEYS,
    SYNTAX_CHROME_KEYS,
    SYNTAX_TOKENS,
    TERMINAL_KEYS,
    UI_OPTIONAL_KEYS,
    UI_REQUIRED_KEYS,
)
from nova_widgets.theme.wcag import contrast_ratio, format_ratio
from tests.nova_navigator.themes.contrast_expected import EXPECTED
from tests.nova_navigator.themes.contrast_roles import ROLE_CANDIDATES
from tests.nova_widgets.theme.test_original_roles import ORIGINAL_ROLES
from tests.nova_widgets.theme.test_palettes import PALETTES

_TEXT_FINDING = re.compile(r"TEXT (?P<ratio>\d\.\d{2}) < (?P<limit>\d\.\d{2}), #(?P<fg>[0-9A-F]{6}) on #(?P<bg>[0-9A-F]{6})")


@pytest.mark.parametrize("name", ROLE_CANDIDATES)
def test_every_candidate_is_a_published_palette_entry(name: str) -> None:
    stray = {f"{key}={role.hex}" for key, roles in ROLE_CANDIDATES[name].items() for role in roles if role.hex.upper() not in PALETTES[name]}
    assert stray == set()


@pytest.mark.parametrize("name", ROLE_CANDIDATES)
def test_every_key_is_a_theme_key(name: str) -> None:
    valid = {
        *(f"ui.{key}" for key in (*UI_REQUIRED_KEYS, *UI_OPTIONAL_KEYS)),
        *(f"filetype.{key}" for key in FILETYPE_KEYS),
        *(f"terminal.{key}" for key in TERMINAL_KEYS),
        *(f"syntax.{key}" for key in (*SYNTAX_CHROME_KEYS, *SYNTAX_TOKENS)),
    }
    assert set(ROLE_CANDIDATES[name]) - valid == set()


@pytest.mark.parametrize("name", ROLE_CANDIDATES)
def test_every_candidate_names_its_source(name: str) -> None:
    unnamed = {key for key, roles in ROLE_CANDIDATES[name].items() if any(not role.source.strip() for role in roles)}
    assert unnamed == set()


def test_palette_themes_are_the_ones_with_a_role_table() -> None:
    assert set(ROLE_CANDIDATES) == {
        "nord",
        "solarized-dark",
        "solarized-light",
        "mc-classic",
        "breeze-dark",
        "breeze-classic",
        "oxygen",
        "oxygen-dark",
    }


def _rgb(hex_value: str) -> tuple[int, int, int]:
    return (int(hex_value[1:3], 16), int(hex_value[3:5], 16), int(hex_value[5:7], 16))


def test_stated_ratios_of_text_findings_match_the_colours_they_name() -> None:
    """The ``TEXT <ratio> < <limit>, #fg on #bg`` prefix of an accepted reason is what the two colours measure."""
    checked = 0
    for name, findings in EXPECTED.items():
        for pair_id, expected in findings.items():
            text = _TEXT_FINDING.match(expected.reason)
            if text is None:
                continue
            ground = _rgb(f"#{text.group('bg')}")
            measured = format_ratio(contrast_ratio(_rgb(f"#{text.group('fg')}"), ground))
            assert measured == text.group("ratio"), f"{name} {pair_id}: states {text.group('ratio')}, measures {measured}"
            checked += 1
    assert checked > 0


_THEMES_DIR = shipped_themes_dir()
# DEC-65 Q2: a [ui] key that no original row of the theme names (ORIGINAL_ROLES) belongs to the Nova-only rows
# (group B) and may carry a value chosen for contrast. The complete group-B key set of every theme is pinned below with
# its shipped value: a new, removed or changed key fails here until the table is updated on purpose.
_GROUP_B_VALUES: dict[str, dict[str, str | int]] = {
    "breeze-classic": {
        "primary": "#3DAEE9",
        "background": "#EFF0F1",
        "panel": "#EFF0F1",
        "on-fill": "#FCFCFC",
        "focus-ring": "#3DAEE9",
        "pane-focus-tint": 0,  # original draws no tint (DEC-58, DEC-68.3)
        "focus-fill-alpha": 30,  # Breeze Blend_Value (breezemetrics.h:176), ACT18 design T1
        "destructive-box": "#DA4453",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-frame": "#232627",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-title": "#232627",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-box": "#232627",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button": "#EFF0F1",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button": "#232627",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button-focus": "#BADCEF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button-focus": "#232627",  # DEC-106: the destructive dialog style, sourced in the theme file
    },
    "breeze-dark": {
        "primary": "#3DAEE9",
        "background": "#202326",
        "panel": "#292C30",
        "on-fill": "#000000",
        "focus-ring": "#3DAEE9",
        "pane-focus-tint": 0,  # original draws no tint (DEC-58, DEC-68.3)
        "focus-fill-alpha": 30,  # Breeze Blend_Value (breezemetrics.h:176), ACT18 design T1
        "destructive-box": "#DA4453",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-frame": "#FCFCFC",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-title": "#FCFCFC",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-box": "#FCFCFC",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button": "#292C30",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button": "#FCFCFC",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button-focus": "#2F5367",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button-focus": "#FCFCFC",  # DEC-106: the destructive dialog style, sourced in the theme file
    },
    "mc-classic": {
        "primary": "#1ABC9C",
        "secondary": "#232627",
        "accent": "#FDBC4B",
        "warning": "#FDBC4B",
        "background": "#1D99F3",
        "panel": "#1ABC9C",
        "on-fill": "#232627",
        "dialog-edge": "#232627",
        "border-focused": "#FCFCFC",
        "footer-key": "#232627",
        "on-footer-key": "#FFFFFF",
        "pane-focus-tint": 0,  # original draws no tint (DEC-58, DEC-68.3)
        "focus-fill-alpha": 0,  # mc input does not change fill on focus, ACT18 design T1
        "destructive-box": "#ED1515",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-frame": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-title": "#FDBC4B",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-box": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button": "#ED1515",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button-focus": "#FCFCFC",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button-focus": "#232627",  # DEC-106: the destructive dialog style, sourced in the theme file
    },
    "nord": {
        "primary": "#88C0D0",
        "accent": "#8FBCBB",
        "warning": "#EBCB8B",
        "error": "#BF616A",
        "success": "#A3BE8C",
        "background": "#2E3440",
        "on-fill": "#2E3440",
        "focus-fill-alpha": 60,  # list.focusBackground #88C0D099, ACT18 design T1
        "dialog-tab-inactive-alpha": 40,  # tab.inactiveForeground #D8DEE966 (nord-color-theme.json:267), DEC-99 R3.4
        "pane-focus-tint": 0,  # original draws no tint (DEC-58, DEC-68.3)
        "destructive-box": "#BF616A",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-frame": "#BF616A",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-title": "#2E3440",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-box": "#2E3440",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button": "#434C5E",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button": "#D8DEE9",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button-focus": "#88C0D0",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button-focus": "#2E3440",  # DEC-106: the destructive dialog style, sourced in the theme file
    },
    "nova-light": {
        "on-error-box": "#F5F5F5",  # analogy (DEC-60): surface; the error box key is no row of the project's own bc7cffc table
        "destructive-box": "#7B001A",  # DEC-106: today's response value, no original
        "destructive-title": "#EDDDE1",  # DEC-106: today's response value, no original
        "on-destructive-box": "#EDDDE1",  # DEC-106: today's response value, no original
    },
    "oxygen": {
        "primary": "#3AA7DD",
        "on-fill": "#000000",
        "focus-ring": "#3AA7DD",
        "focus-fill-alpha": 25,  # Nova template, Oxygen has no focus fill, ACT18 design T1
        "pane-focus-tint": 0,  # original draws no tint (DEC-58, DEC-68.3)
        "destructive-box": "#BF0303",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-frame": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-title": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-box": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button": "#DFDCD9",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button": "#221F1E",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button-focus": "#3AA7DD",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button-focus": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
    },
    "oxygen-dark": {
        "primary": "#F79F52",
        "on-fill": "#000000",
        "focus-ring": "#F0D5C2",
        "focus-fill-alpha": 25,  # Nova template, Oxygen has no focus fill, ACT18 design T1
        "pane-focus-tint": 0,  # original draws no tint (DEC-58, DEC-68.3)
        "destructive-box": "#BF0303",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-frame": "#FFE8DF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-title": "#FFE8DF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-box": "#FFE8DF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button": "#393532",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button": "#FFEAE1",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button-focus": "#F0D5C2",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button-focus": "#262423",  # DEC-106: the destructive dialog style, sourced in the theme file
    },
    "solarized-dark": {
        "primary": "#2AA198",
        "secondary": "#586E75",
        "warning": "#B58900",
        "error": "#DC322F",
        "success": "#859900",
        "background": "#002B36",
        "border-blurred": "#839496",
        "on-fill": "#FDF6E3",
        "focus-fill-alpha": 60,  # focusBorder #2AA19899, ACT18 design T1
        "dialog-tab-inactive": "#93A1A1",  # tab.inactiveForeground (solarized-dark-color-theme.json:463), DEC-99 R3.5
        "dialog-tab-inactive-alpha": 100,  # a solid colour in the port
        "pane-focus-tint": 0,  # original draws no tint (DEC-58, DEC-68.3)
        "destructive-box": "#571B26",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-frame": "#A92049",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-title": "#FFEAEA",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-box": "#FFEAEA",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button": "#196E6C",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button-focus": "#2AA198",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button-focus": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
    },
    "solarized-light": {
        "secondary": "#073642",
        "warning": "#CB4B16",
        "error": "#DC322F",
        "success": "#859900",
        "background": "#FDF6E3",
        "on-fill": "#002B36",
        "focus-fill-alpha": 60,  # analogy to the dark port's 0x99, ACT18 design T1, Q5
        "dialog-tab-inactive": "#586E75",  # tab.inactiveForeground (solarized-light-color-theme.json:439), DEC-99 R3.5
        "dialog-tab-inactive-alpha": 50,  # design §3.10 tabs 100 % / 50 %
        "pane-focus-tint": 0,  # original draws no tint (DEC-58, DEC-68.3)
        "destructive-box": "#DC322F",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-frame": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-title": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-box": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button": "#AC9D57",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
        "destructive-button-focus": "#B58900",  # DEC-106: the destructive dialog style, sourced in the theme file
        "on-destructive-button-focus": "#FFFFFF",  # DEC-106: the destructive dialog style, sourced in the theme file
    },
}


@pytest.mark.parametrize("name", sorted(ORIGINAL_ROLES))
def test_group_b_keys_are_exclusive_to_group_b(name: str) -> None:
    """Every [ui] key outside the original rows is pinned, and no pinned key is an original row (DEC-65 Q2)."""
    now = tomllib.loads((_THEMES_DIR / f"{name}.toml").read_text())["ui"]
    group_b = _GROUP_B_VALUES[name]
    assert {key: value for key, value in now.items() if key not in ORIGINAL_ROLES[name]} == group_b
    assert set(group_b) & set(ORIGINAL_ROLES[name]) == set()


# ACT18 M4: mc's dialog variant colours are all the dfocus cyan (no role-valid warning yellow any more), so the warning box findings are accepted, not cleared
_GROUP_B_CLEARED = {
    "mc-classic": {"datatable.fixed"},
}


@pytest.mark.parametrize("name", _GROUP_B_CLEARED)
def test_group_b_role_valid_colours_clear_their_findings(name: str) -> None:
    report = check_theme(load_themes([_THEMES_DIR]).themes[name], PAIRS, STATE_PAIRS)
    assert {finding.pair_id for finding in report.findings} & _GROUP_B_CLEARED[name] == set()
