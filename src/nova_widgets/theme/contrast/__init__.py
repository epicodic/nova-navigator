"""WCAG contrast check of theme colour pairs (REQ-21); see ``docs/themes.md``.

Not re-exported from ``nova_widgets.theme`` (import cycle with ``theme/build.py``).
"""

from nova_widgets.theme.contrast.check import check_theme, pair_colors
from nova_widgets.theme.contrast.model import (
    DIM_MIN,
    FAINT_MIN,
    FIELD_MIN,
    GRAPHIC_MIN,
    INACTIVE_MIN,
    LABEL_MIN,
    MARK_MIN,
    SEMANTIC_MIN,
    TEXT_MIN,
    Finding,
    Kind,
    Layer,
    Pair,
    ThemeReport,
    threshold_for,
)
from nova_widgets.theme.contrast.resolve import (
    effective_background,
    evaluate,
    expression_variables,
    resolve_variables,
    theme_keys,
)
from nova_widgets.theme.contrast.wcag import contrast_ratio, format_ratio, relative_luminance

__all__ = [
    "DIM_MIN",
    "FAINT_MIN",
    "FIELD_MIN",
    "GRAPHIC_MIN",
    "INACTIVE_MIN",
    "LABEL_MIN",
    "MARK_MIN",
    "SEMANTIC_MIN",
    "TEXT_MIN",
    "Finding",
    "Kind",
    "Layer",
    "Pair",
    "ThemeReport",
    "check_theme",
    "contrast_ratio",
    "effective_background",
    "evaluate",
    "expression_variables",
    "format_ratio",
    "pair_colors",
    "relative_luminance",
    "resolve_variables",
    "theme_keys",
    "threshold_for",
]
