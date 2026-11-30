"""The role-candidate table of the palette themes lists only published palette colours of real theme keys (DEC-45)."""

from __future__ import annotations

import pytest

from nova_widgets.theme.schema import FILETYPE_KEYS, SYNTAX_CHROME_KEYS, SYNTAX_TOKENS, TERMINAL_KEYS, UI_OPTIONAL_KEYS, UI_REQUIRED_KEYS
from tests.nova_navigator.themes.contrast_roles import ROLE_CANDIDATES
from tests.nova_widgets.theme.test_palettes import PALETTES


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
    assert set(ROLE_CANDIDATES) == {"nord", "solarized-dark", "solarized-light", "mc-classic"}
