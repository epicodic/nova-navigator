"""Every app that shows Nova widgets supplies the Nova CSS variables (ACT11, DEC-41 ruling 5)."""

from __future__ import annotations

from typing import Any

import pytest
from textual.app import App

from nova_editor.app import NovaEditApp
from nova_navigator.key_probe import KeyProbeApp
from nova_navigator.nova_navigator import NovaNavigator
from nova_widgets.example import ExampleApp
from nova_widgets.theme import variable_defaults
from tools import dialog_tester, widget_tester
from tools._view_app import ProbeApp

HOSTS: list[type[App[Any]]] = [
    NovaNavigator, NovaEditApp, KeyProbeApp, ExampleApp, ProbeApp,
    widget_tester.WidgetTesterApp, dialog_tester._RunnerApp, dialog_tester._ScreenshotApp,
]  # fmt: skip
DERIVED = {"on-primary", "on-secondary", "on-accent", "primary-hover", "cursor", "on-cursor", "selected", "dialog", "on-dialog", "error-tint", "success-strong"}


def test_variable_defaults_carry_the_derived_variables() -> None:
    assert set(variable_defaults()) >= DERIVED


@pytest.mark.usefixtures("plain_host_defaults")
@pytest.mark.parametrize("host", HOSTS, ids=lambda host: host.__name__)
def test_every_host_overrides_get_theme_variable_defaults(host: type[App[Any]]) -> None:
    assert host.get_theme_variable_defaults is not App.get_theme_variable_defaults
    assert host.get_theme_variable_defaults(host.__new__(host)) == variable_defaults()
