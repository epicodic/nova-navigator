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

DESTRUCTIVE_KEYS = (  # DEC-106: the own style of dangerous dialogs
    "destructive-box",
    "on-destructive-box",
    "destructive-frame",
    "destructive-title",
    "destructive-button",
    "on-destructive-button",
    "destructive-button-focus",
    "on-destructive-button-focus",
)

BUTTON_SUFFIXES = ("", "-primary", "-success", "-warning", "-error")  # the roles of a dialog button: default, primary, success, warning, error
BUTTON_PARTS = ("fill", "label", "label-disabled", "edge", "focus-fill", "focus-label", "focus-edge")
DESTRUCTIVE_VARIABLES = (
    "destructive-box", "on-destructive-box", "destructive-frame", "destructive-title",
    "destructive-response-box", "on-destructive-response-box", "destructive-response-frame", "destructive-response-title",
    *(f"destructive-button-{part}{suffix}" for part in BUTTON_PARTS for suffix in BUTTON_SUFFIXES),
)  # fmt: skip

# Derived variables a Nova theme gains beyond its pinned `NOVA_DERIVED` values (their defaults are asserted in test_act18_fix_keys.py).
NOVA_DERIVED_ADDITIONS = frozenset({*CHROME_KEYS, "popup-title", "error-box-title", "response-title", "response-frame", "dialog-tab", "dialog-tab-inactive", "icon-hover", *DESTRUCTIVE_VARIABLES})
