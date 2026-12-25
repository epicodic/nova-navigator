"""What a user sees: the rendered cells of every shipped theme against the reference of its original (DEC-69.3).

The variable-level checks (``nn --check-themes``, ``test_original_roles``) compare what a theme sets; this module renders
the views of ``tools.theme_screenshots`` and reads the colour of the character cell that draws each role, so a variable
a widget does not use (DEC-69.2: the dialog input), or a row whose text hides in its fill (DEC-69.1), is caught.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest

from nova_navigator.config import conf_
from nova_widgets.theme import SHIPPED_ORDER, load_themes, shipped_themes_dir
from nova_widgets.theme.contrast.resolve import resolve_variables
from tests._utils.shared_results import run_directory, shared_result
from tests.nova_navigator.themes.rendered_differences import DIFFERENCES
from tests.nova_navigator.themes.rendered_reference import GRADIENT, REFERENCE
from tests.nova_navigator.themes.rendered_roles import ROLE_CELLS, Grid, sample_role
from tools import theme_screenshots as ts

_VIEWS = sorted({spec.view for spec in ROLE_CELLS.values()} | {"main", "menu-highlight", "menu-input", "dialog"})
_THEMES = load_themes([shipped_themes_dir()]).themes
_TOLERANCE = 1  # per channel: Textual's colour maths rounds once


@pytest.fixture(scope="module", autouse=True)
def _restore_global_config() -> Iterator[None]:
    """Renders load configs into the global ``conf_``; restore its state so later tests see none of it."""
    previous = dict(vars(conf_))
    yield
    vars(conf_).clear()
    vars(conf_).update(previous)


class _Renders(Mapping[str, dict[str, Grid]]):
    """``{theme: {view: Grid}}`` for every shipped theme and every view a role is drawn in.

    A theme is rendered when it is first asked for, once per test run: the xdist workers share the renders.
    """

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._loaded: dict[str, dict[str, Grid]] = {}

    def __getitem__(self, theme: str) -> dict[str, Grid]:
        if theme not in self._loaded:
            self._loaded[theme] = shared_result(self._directory, theme, lambda: self._render(theme))
        return self._loaded[theme]

    def __iter__(self) -> Iterator[str]:
        # From the last theme: a worker that iterates them all meets the ones rendering the first themes halfway.
        return reversed(SHIPPED_ORDER)

    def __len__(self) -> int:
        return len(SHIPPED_ORDER)

    def _render(self, theme: str) -> dict[str, Grid]:
        root = self._directory / theme
        root.mkdir(exist_ok=True)
        grids: dict[str, Grid] = {}
        for view in _VIEWS:
            sample = ts.build_sample(root)
            grids[view] = Grid(asyncio.run(ts.render_view(theme, view, sample, root / "config")))
        return grids


@pytest.fixture(scope="module")
def renders(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> _Renders:
    return _Renders(run_directory(request.config, tmp_path_factory, "role-renders"))


def _channels(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _same(first: str, second: str) -> bool:
    return all(abs(a - b) <= _TOLERANCE for a, b in zip(_channels(first), _channels(second), strict=True))


_ROWS = [(theme, role) for theme, roles in REFERENCE.items() for role in roles]


@pytest.mark.parametrize(("theme", "role"), _ROWS)
def test_rendered_role_equals_the_reference_or_is_a_listed_difference(renders: _Renders, theme: str, role: str) -> None:
    reference, _source = REFERENCE[theme][role]
    rendered = sample_role(role, renders[theme])
    listed = DIFFERENCES.get(theme, {}).get(role)
    if listed is not None:
        assert rendered == listed[0].upper(), f"{theme} {role}: the listed difference changed ({listed[1]})"
        assert reference == GRADIENT or not _same(rendered, reference), f"{theme} {role}: listed but equal to the reference"
    else:
        assert reference != GRADIENT
        assert _same(rendered, reference), f"{theme} {role}: rendered {rendered}, the original draws {reference}"


def test_every_listed_difference_has_a_reference_row() -> None:
    for theme, roles in DIFFERENCES.items():
        for role in roles:
            assert role in REFERENCE[theme], f"{theme} {role}: a difference needs a reference row"


def test_no_text_is_drawn_in_its_own_fill(renders: _Renders) -> None:
    """A letter or digit whose colour equals its fill cannot be read (DEC-69.1); box and block glyphs are lines, not text."""
    hidden = [
        f"{theme} {view} line {line}: {cell.char!r} {cell.fg}"
        for theme, grids in renders.items()
        for view, grid in grids.items()
        if view != "terminal"  # the terminal view prints ANSI colour strips on purpose, black on black included
        for (line, _column), cell in sorted(grid.cells.items())
        if cell.char.isalnum() and cell.fg == cell.bg
    ]
    assert hidden == []


@pytest.mark.parametrize("theme", SHIPPED_ORDER)
def test_dialog_input_is_drawn_in_the_themes_input_colours(renders: _Renders, theme: str) -> None:
    """The field fill and text of a dialog input, unfocused and focused, are the theme's ``$input`` and ``$on-input`` (DEC-69.2)."""
    variables = resolve_variables(_THEMES[theme])
    field, text = variables["input"].upper(), variables["on-input"].upper()
    assert sample_role("in", renders[theme]) == field
    assert sample_role("in-t", renders[theme]) == text
    if "focus-ring" in _THEMES[theme].ui:  # the focused field is the ring colour at `focus-fill-alpha` % over the field (ACT18, C2)
        assert sample_role("in-f-bg", renders[theme]) == variables["focus-fill"].upper()
