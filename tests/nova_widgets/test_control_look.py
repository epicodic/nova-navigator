"""The restored control look: borderless fields in the fill tone, a coloured focus field and variant buttons (ACT14 Task 5).

Before ACT11 the flat Button and the Input drew no grey frame: the field edge was the surface tone, the focused field took
``$primary 25%``, and a variant button had its variant fill with a coloured label (the look of ``2-controls-original-nova.png``).
"""

from __future__ import annotations

import pytest
from textual.app import App, ComposeResult
from textual.color import Color

from nova_widgets.flat_widgets import Button, Input
from nova_widgets.theme import build_textual_theme, load_themes, shipped_themes_dir, variable_defaults
from nova_widgets.theme.model import ResolvedTheme

_THEMES = load_themes([shipped_themes_dir()]).themes


class _ControlApp(App[None]):
    def __init__(self, theme: ResolvedTheme) -> None:
        super().__init__()
        self.register_theme(build_textual_theme(theme))
        self.theme = theme.name

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return variable_defaults()

    def compose(self) -> ComposeResult:
        yield Input(id="field")
        yield Button("OK", id="ok", variant="primary")
        yield Button("Cancel", id="cancel")


@pytest.mark.asyncio
async def test_nova_dark_controls_have_no_grey_frame() -> None:
    app = _ControlApp(_THEMES["nova-dark"])
    async with app.run_test() as pilot:
        await pilot.pause()
        app.set_focus(None)  # the field takes focus on start-up; the edge under test is the blurred one
        await pilot.pause()
        variables = app.get_css_variables()
        field = app.query_one("#field", Input)
        assert field.styles.border_top[1].rgb == Color.parse(variables["surface"]).rgb  # fill-tone edge
        assert field.styles.border_top[1].rgb != Color.parse("#8A8A8A").rgb
        assert app.query_one("#cancel", Button).styles.border_top[1].rgb == Color.parse(variables["surface"]).rgb
        button = app.query_one("#ok", Button)
        assert button.styles.color.rgb == Color.parse(variables["text-primary"]).rgb  # coloured label
        assert button.styles.background.rgb == Color.parse(variables["primary-muted"]).rgb  # variant fill
        field.focus()
        await pilot.pause()
        assert field.styles.background.rgb != Color.parse(variables["surface"]).rgb  # coloured focus field


@pytest.mark.asyncio
@pytest.mark.parametrize("name", sorted(_THEMES))
async def test_no_control_frame_is_the_theme_border_blurred(name: str) -> None:
    app = _ControlApp(_THEMES[name])
    async with app.run_test() as pilot:
        await pilot.pause()
        app.set_focus(None)
        await pilot.pause()
        variables = app.get_css_variables()
        surface = Color.parse(variables["surface"]).rgb
        border = Color.parse(variables["border-blurred"]).rgb
        field = app.query_one("#field", Input)
        assert border == surface or field.styles.border_top[1].rgb != border
        # the default-variant button: a variant button's frame is its own fill tone, which can equal border-blurred by chance
        button = app.query_one("#cancel", Button)
        assert border == surface or button.styles.border_top[1].rgb != border
