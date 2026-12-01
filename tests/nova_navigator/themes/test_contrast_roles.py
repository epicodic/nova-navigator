"""The role-candidate table of the palette themes lists only published palette colours of real theme keys (DEC-45)."""

from __future__ import annotations

import re
import subprocess
import tomllib
from pathlib import Path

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

_TEXT_FINDING = re.compile(
    r"TEXT (?P<ratio>\d\.\d{2}) < (?P<limit>\d\.\d{2}), #(?P<fg>[0-9A-F]{6}) on #(?P<bg>[0-9A-F]{6}): "
    r"role (?P<role>[\w.-]+); best role-valid ratio (?P<best>\d\.\d{2})"
)
_ROLE = re.compile(r"role (?P<role>[\w.-]+)")
_TEXT_MIN = 4.5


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


# Breeze and Oxygen only: the older themes have role-less DIM rows and wider stated-vs-computed gaps.
@pytest.mark.parametrize("name", ["breeze-dark", "breeze-classic", "oxygen", "oxygen-dark"])
def test_accepted_findings_are_capped_by_their_role_candidates(name: str) -> None:
    """Each accepted finding of a palette theme names a role that is in the table.

    For TEXT findings, no candidate of that role clears the threshold on the finding's ground and the stated
    ratios match the computed ones. DIM and GRAPHIC rows get only the role-membership check.
    """
    candidates = ROLE_CANDIDATES[name]
    for pair_id, expected in EXPECTED.get(name, {}).items():
        if pair_id.startswith("state."):
            continue  # state findings compare two fills, not a role of the table (ACT14, tests/.../test_contrast_originals.py)
        if expected.status == "proposed" or "DEC-40 rule 3" not in expected.reason:
            # ACT15 Task 8: proposed findings are decided role by role; accepted ones carry DEC-58, REQ-21, a named gap or
            # DEC-40 rule 1 reasons, which name no role. Only a DEC-40 rule 3 reason is capped by the role candidates.
            continue
        role_match = _ROLE.search(expected.reason)
        assert role_match is not None, pair_id
        role = role_match.group("role")
        assert role in candidates, f"{pair_id}: role {role} is not in the table"
        text = _TEXT_FINDING.match(expected.reason)
        if text is None:
            continue
        ground = _rgb(f"#{text.group('bg')}")
        best = max(contrast_ratio(_rgb(role_candidate.hex), ground) for role_candidate in candidates[role])
        assert format_ratio(contrast_ratio(_rgb(f"#{text.group('fg')}"), ground)) == text.group("ratio"), pair_id
        assert float(text.group("limit")) == _TEXT_MIN, pair_id
        assert best < _TEXT_MIN, f"{pair_id}: a role candidate reaches {best:.2f}"
        assert abs(float(text.group("best")) - best) <= 0.01, f"{pair_id}: stated best {text.group('best')}, computed {best:.2f}"


_GROUP_B_BASE = "b0326ba"  # the commit before ACT15 Task 7: values changed since then must be exclusive to group B (DEC-65 Q2)
_THEMES_DIR = shipped_themes_dir()


def _base_ui(name: str) -> dict[str, str] | None:
    path = f"src/nova_widgets/theme/themes/{name}.toml"
    result = subprocess.run(["git", "show", f"{_GROUP_B_BASE}:{path}"], capture_output=True, text=True, cwd=Path(__file__).parents[3], check=False)
    if result.returncode != 0:
        return None
    return tomllib.loads(result.stdout).get("ui", {})


@pytest.mark.parametrize("name", sorted(ORIGINAL_ROLES))
def test_group_b_keys_are_exclusive_to_group_b(name: str) -> None:
    """A [ui] value changed by Task 7 is never a key of an original row (DEC-58)."""
    base = _base_ui(name)
    if base is None:
        pytest.skip("base commit not available")
    now = tomllib.loads((_THEMES_DIR / f"{name}.toml").read_text())["ui"]
    changed = {key for key in now.keys() | base.keys() if now.get(key) != base.get(key)}
    assert changed & set(ORIGINAL_ROLES[name]) == set()


_GROUP_B_CLEARED = {
    "mc-classic": {"dialog.warning.border", "dialog.warning.title", "datatable.fixed"},
}


@pytest.mark.parametrize("name", _GROUP_B_CLEARED)
def test_group_b_role_valid_colours_clear_their_findings(name: str) -> None:
    report = check_theme(load_themes([_THEMES_DIR]).themes[name], PAIRS, STATE_PAIRS)
    assert {finding.pair_id for finding in report.findings} & _GROUP_B_CLEARED[name] == set()
