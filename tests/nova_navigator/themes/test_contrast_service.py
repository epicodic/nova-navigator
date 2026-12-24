"""The start-up warning for user themes with low-contrast pairs."""

from __future__ import annotations

from pathlib import Path

import pytest
from textual.color import ColorParseError

import nova_navigator.themes.service as service_module
from nova_navigator.themes.service import ThemeService
from nova_widgets.theme import shipped_themes_dir
from nova_widgets.theme.contrast import Kind, Layer, Pair
from tests.nova_navigator.themes.support import MY_BLUE, ThemeEnv

GOOD = (Pair("t.ok", "ok", "$foreground", (Layer("$background"),), Kind.GRAPHIC, "t"),)
BAD = (Pair("t.bad", "bad", "$background", (Layer("$background"),), Kind.TEXT, "t"),)
FLAT = 'base = "nord"\ndark = true\n\n[ui]\nforeground = "#2E3440"\nbackground = "#2E3440"\n'


def _write(user_dir: Path, name: str, text: str) -> None:
    user_dir.mkdir(parents=True, exist_ok=True)
    (user_dir / name).write_text(text)


def _contrast(service: ThemeService) -> list[str]:
    return [notice.message for notice in service.notices if notice.title == "Theme contrast"]


def test_failing_user_theme_gets_exactly_one_warning(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    _write(user_dir, "my-blue.toml", MY_BLUE)
    service = ThemeService(user_dir, "nord", pairs=BAD)
    assert _contrast(service) == ["Theme 'my-blue' has 1 low-contrast color pairs. Run: nn --check-themes my-blue"]
    notice = next(n for n in service.notices if n.title == "Theme contrast")
    assert notice.severity == "warning"
    assert service.is_available("my-blue")


def test_clean_user_theme_gets_no_warning(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    _write(user_dir, "my-blue.toml", MY_BLUE)
    assert _contrast(ThemeService(user_dir, "nord", pairs=GOOD)) == []


def test_shipped_themes_never_warn_even_with_a_failing_table(tmp_path: Path) -> None:
    assert _contrast(ThemeService(tmp_path / "themes", "nord", pairs=BAD)) == []


def test_user_copy_identical_to_a_shipped_theme_does_not_warn(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    _write(user_dir, "nord.toml", (shipped_themes_dir() / "nord.toml").read_text())
    assert _contrast(ThemeService(user_dir, "nord", pairs=BAD)) == []


def test_user_override_of_a_shipped_name_warns_once(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    _write(user_dir, "nord.toml", 'base = "nova-dark"\ndark = true\n\n[ui]\nprimary = "#010203"\n')
    assert len(_contrast(ThemeService(user_dir, "nord", pairs=BAD))) == 1


def test_a_colour_parse_error_in_the_check_never_blocks_the_service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _unparsable(*_: object, **__: object) -> None:
        raise ColorParseError("not a colour")

    user_dir = tmp_path / "themes"
    _write(user_dir, "my-blue.toml", MY_BLUE)
    monkeypatch.setattr(service_module, "check_theme", _unparsable)
    service = ThemeService(user_dir, "nord", pairs=BAD)
    assert _contrast(service) == []
    assert service.is_available("my-blue")


def test_an_unexpected_error_in_the_contrast_step_never_blocks_the_service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _broken(*_: object, **__: object) -> None:
        raise RuntimeError("boom")

    user_dir = tmp_path / "themes"
    _write(user_dir, "my-blue.toml", MY_BLUE)
    monkeypatch.setattr(service_module, "check_theme", _broken)
    service = ThemeService(user_dir, "nord", pairs=BAD)
    assert _contrast(service) == []
    assert service.is_available("my-blue")
    assert service.initial_name == "nord"


@pytest.mark.asyncio
async def test_low_contrast_user_theme_warns_once_in_the_running_app(theme_env: ThemeEnv) -> None:
    theme_env.write_user_theme("flat.toml", FLAT)
    app = theme_env.make_app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await pilot.pause()
        titles = [n.title for n in app._notifications]  # test-only private access, as in test_app_themes
        assert titles.count("Theme contrast") == 1
        assert app.theme_service.is_available("flat")
