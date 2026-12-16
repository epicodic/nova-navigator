"""Every app that shows Nova widgets supplies the Nova CSS variables (ACT11, DEC-41 ruling 5, DEC-42)."""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any

import pytest
from textual.app import App

from nova_editor.app import NovaEditApp
from nova_editor.widget import NovaTextArea
from nova_navigator.key_probe import KeyProbeApp
from nova_navigator.nova_navigator import NovaNavigator
from nova_widgets.example import ExampleApp
from nova_widgets.theme import variable_defaults
from tools import dialog_tester, widget_tester
from tools._view_app import ProbeApp

HOSTS: dict[str, Callable[[], App[Any]]] = {
    "NovaNavigator": NovaNavigator,
    "NovaEditApp": NovaEditApp,
    "KeyProbeApp": KeyProbeApp,
    "ExampleApp": ExampleApp,
    "ProbeApp": lambda: ProbeApp(NovaTextArea()),
    "WidgetTesterApp": widget_tester.WidgetTesterApp,
}
_ROLES = ("primary", "success", "warning", "error")
DIALOG_BUTTON = {f"dialog-button-{part}{role}" for part in ("fill", "label", "edge", "focus-fill", "focus-label", "focus-edge") for role in ("", *(f"-{role}" for role in _ROLES))}
DIALOG_SCOPED = (
    DIALOG_BUTTON | {f"dialog-{name}" for name in ("border", "title", "edge", "field-edge", *_ROLES)} | {f"dialog-{role}-hover" for role in _ROLES} | {f"dialog-edge-{role}" for role in _ROLES}
)
DERIVED = {
    "on-primary",
    "on-secondary",
    "on-accent",
    "primary-hover",
    "cursor",
    "on-cursor",
    "selected",
    "dialog",
    "on-dialog",
    "error-tint",
    "success-strong",
    "compare-left-only",
    "compare-right-only",
    "compare-different",
    "response-background",
    "on-response-background",
    "on-menu",
    "menu",
    "menu-frame",
    "menu-shortcut",
    "menu-disabled",
    "menu-highlight",
    "on-menu-highlight",
    "menu-highlight-frame",
    "on-menubar",
    "menubar",
    "menubar-active",
    "on-menubar-active",
    "pane-header",
    "border-focused",
    "on-selected",
    "input",
    "on-input",
    "field-selection-background",
    "field-selection-foreground",
    "footer-key-background",
    "footer-key-foreground",
    "hintbar-label",
    "hintbar-key",
    "on-hintbar-key",
    "list-cursor-blurred",
    "focus-fill",
    "focus-edge",
    "focus-frame",
    "dialog-frame-success",
    "dialog-frame-warning",
    "dialog-frame-error",
    "error-box",
    "on-error-box",
    "dialog-error-frame",
} | DIALOG_SCOPED


def test_variable_defaults_carry_the_derived_variables() -> None:
    assert set(variable_defaults()) >= DERIVED


@pytest.mark.usefixtures("plain_host_defaults")
@pytest.mark.parametrize("name", list(HOSTS))
def test_every_host_supplies_the_derived_variables(name: str) -> None:
    variables = HOSTS[name]().get_css_variables()
    assert set(variables) >= DERIVED


@pytest.mark.usefixtures("plain_host_defaults")
def test_dialog_tester_hosts_render_a_dialog_that_uses_the_derived_variables(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(sys, "argv", ["dialog_tester", "ResponseDialog", "--screenshot"])
    dialog_tester.main()
    assert "<svg" in capsys.readouterr().out
