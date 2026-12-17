"""Key sets shared by the theme tests: the optional keys added by ACT18 and the derived variables Nova dark may gain."""

from __future__ import annotations

CHROME_KEYS = ("collapsible", "on-collapsible", "popup", "on-popup", "popup-border")  # ACT18 C4/C7

ACT18_FIX_KEYS = (  # DEC-99 R2/R3
    "popup-title",
    "error-box-title",
    "response-frame",
    "dialog-button-default",
    "dialog-button-default-edge",
    "dialog-tab",
    "dialog-tab-inactive",
    "dialog-tab-inactive-alpha",
    "icon-hover",
)

# Derived variables a Nova theme gains beyond its pinned `NOVA_DERIVED` values (their defaults are asserted in test_act18_fix_keys.py).
NOVA_DERIVED_ADDITIONS = frozenset({*CHROME_KEYS, "popup-title", "error-box-title", "response-title", "response-frame", "dialog-tab", "dialog-tab-inactive", "icon-hover"})
