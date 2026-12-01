"""Background fills shared by the contrast pair tables (``contrast_pairs`` and ``state_pairs``)."""

from __future__ import annotations

from nova_widgets.theme.contrast import Layer

SURFACE = (Layer("$surface"),)
FOCUSED_ROW = (Layer("$surface"), Layer("$foreground 5%", tint=True))  # nn.tcss:23, the focused pane's background-tint
