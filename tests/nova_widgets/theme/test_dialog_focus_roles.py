"""The dialog roles of nova-dark resolve to the foreground colour the Nova dark identity is built on (ACT18, C6, DEC-97).

``on-dialog`` is the text colour of a dialog: it equals ``foreground``, so a dialog title drawn in it is visible on a
dialog fill. The reference is the nova-dark template (``nova-dark.toml``) and the derived table
(``nova_derived_expected.py``), both ``#E0E0E0``.
"""

from __future__ import annotations

from nova_widgets.theme import load_themes, shipped_themes_dir, theme_variables


def test_on_dialog_equals_nova_dark_foreground() -> None:
    theme = load_themes([shipped_themes_dir()]).themes["nova-dark"]
    variables = {**theme.ui, **theme_variables(theme)}
    assert variables["on-dialog"] == variables["foreground"] == "#E0E0E0"
