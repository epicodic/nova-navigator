"""The role-candidate table of the palette themes lists only published palette colours of real theme keys (DEC-45)."""

from __future__ import annotations

import re
import tomllib

import pytest

from nova_navigator.themes.contrast_pairs import PAIRS
from nova_navigator.themes.state_pairs import STATE_PAIRS
from nova_widgets.theme import load_themes, shipped_themes_dir
from nova_widgets.theme.contrast import check_theme
from nova_widgets.theme.schema import FILETYPE_KEYS, SYNTAX_CHROME_KEYS, SYNTAX_TOKENS, TERMINAL_KEYS, UI_OPTIONAL_KEYS, UI_REQUIRED_KEYS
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
    assert set(ROLE_CANDIDATES) == {"nord", "solarized-dark", "solarized-light", "mc-classic", "breeze-dark", "breeze-classic", "oxygen", "oxygen-dark"}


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
# [ui] values that were moved for the Nova-only rows (the original draws no such role), with their shipped value.
# A value in this table must never also be a key of an original row, and the theme must still carry it.
_GROUP_B_VALUES: dict[str, dict[str, str]] = {
    "mc-classic": {"secondary": "#232627", "dialog-warning": "#FDBC4B"},
}


@pytest.mark.parametrize("name", sorted(ORIGINAL_ROLES))
def test_group_b_keys_are_exclusive_to_group_b(name: str) -> None:
    """A [ui] value moved for a Nova-only row is never a key of an original row (DEC-58)."""
    now = tomllib.loads((_THEMES_DIR / f"{name}.toml").read_text())["ui"]
    group_b = _GROUP_B_VALUES.get(name, {})
    assert {key: now.get(key) for key in group_b} == group_b
    assert set(group_b) & set(ORIGINAL_ROLES[name]) == set()


_GROUP_B_CLEARED = {
    "mc-classic": {"dialog.warning.border", "dialog.warning.title", "datatable.fixed"},
}


@pytest.mark.parametrize("name", _GROUP_B_CLEARED)
def test_group_b_role_valid_colours_clear_their_findings(name: str) -> None:
    report = check_theme(load_themes([_THEMES_DIR]).themes[name], PAIRS, STATE_PAIRS)
    assert {finding.pair_id for finding in report.findings} & _GROUP_B_CLEARED[name] == set()
