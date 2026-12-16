"""Tests for `nn --check-themes`."""

from __future__ import annotations

import io
from dataclasses import replace
from pathlib import Path

import pytest

from nova_navigator import main as main_module
from nova_navigator.themes.contrast import format_report, run_check_themes
from nova_navigator.themes.state_pairs import STATE_PAIRS
from nova_widgets.theme import load_themes, ordered_theme_names, shipped_themes_dir
from nova_widgets.theme.contrast import (
    Finding,
    Kind,
    Layer,
    Pair,
    StateFinding,
    StatePair,
    ThemeReport,
    Tier,
    check_theme,
    contrast_ratio,
    format_ratio,
)
from tests.nova_navigator.themes.support import INVALID, MY_BLUE

# FRAME: mc classic draws white on the Breeze blue (2.96, DEC-58), which a GRAPHIC pair would report; this pair only has to pass.
PASSING = (Pair("t.ok", "ok", "$foreground", (Layer("$background"),), Kind.FRAME, "t"),)
FAILING = (Pair("t.bad", "background on itself", "$background", (Layer("$background"),), Kind.TEXT, "t.py:1"),)


def _run(args: list[str], user_dir: Path, pairs: tuple[Pair, ...] = PASSING, state_pairs: tuple[StatePair, ...] = ()) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run_check_themes(args, user_dir, out, err, pairs=pairs, state_pairs=state_pairs)
    return code, out.getvalue(), err.getvalue()


def test_name_without_findings_exits_zero(tmp_path: Path) -> None:
    code, out, err = _run(["nord"], tmp_path / "themes")
    assert code == 0
    assert out.splitlines()[0] == "nord  OK  1 pairs checked"
    assert out.splitlines()[-1] == "1 themes checked, 0 with findings"
    assert err == ""


def test_name_with_findings_exits_one_and_names_the_pair(tmp_path: Path) -> None:
    code, out, _ = _run(["nord"], tmp_path / "themes", FAILING)
    assert code == 1
    assert "nord  FAIL  1 of 1 pairs below threshold" in out
    assert "TEXT" in out
    assert "t.bad (background on itself)" in out
    assert "keys: ui.background" in out
    assert out.splitlines()[-1] == "1 themes checked, 1 with findings"


def test_no_argument_checks_every_available_theme(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    user_dir.mkdir()
    (user_dir / "my-blue.toml").write_text(MY_BLUE)
    code, out, _ = _run([], user_dir)
    assert code == 0
    shipped_count = len(ordered_theme_names(load_themes([shipped_themes_dir()]).themes))
    assert out.splitlines()[-1] == f"{shipped_count + 1} themes checked, 0 with findings"
    assert "my-blue  OK" in out


def test_unknown_name_exits_two_with_message_on_stderr(tmp_path: Path) -> None:
    code, out, err = _run(["no-such-theme"], tmp_path / "themes")
    assert code == 2
    assert "unknown theme 'no-such-theme'" in err
    assert out == ""


def test_path_argument_checks_that_file(tmp_path: Path) -> None:
    path = tmp_path / "mine.toml"
    path.write_text(MY_BLUE)
    code, out, _ = _run([str(path)], tmp_path / "themes", FAILING)
    assert code == 1
    assert "mine  FAIL" in out


def test_invalid_path_theme_is_a_load_error(tmp_path: Path) -> None:
    path = tmp_path / "bad.toml"
    path.write_text(INVALID)
    code, out, err = _run([str(path)], tmp_path / "themes")
    assert code == 2
    assert "primary" in err
    assert "bad  OK" not in out


def test_missing_path_is_an_error(tmp_path: Path) -> None:
    code, _, err = _run([str(tmp_path / "missing.toml")], tmp_path / "themes")
    assert code == 2
    assert "missing.toml" in err


def test_broken_user_file_is_reported_when_checking_everything(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    user_dir.mkdir()
    (user_dir / "bad.toml").write_text(INVALID)
    code, _, err = _run([], user_dir)
    assert code == 2
    assert "primary" in err


def test_broken_user_file_does_not_fail_a_named_shipped_check(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    user_dir.mkdir()
    (user_dir / "bad.toml").write_text(INVALID)
    code, _, err = _run(["nord"], user_dir)
    assert code == 0
    assert err == ""


def test_identical_pairs_collapse_into_one_row() -> None:
    twins = (
        Pair("t.a", "first", "$background", (Layer("$background"),), Kind.TEXT, "t"),
        Pair("t.b", "second", "$background", (Layer("$background"),), Kind.TEXT, "t"),
    )
    theme = load_themes([shipped_themes_dir()]).themes["nord"]
    text = format_report(check_theme(theme, twins))
    assert text.count("1.00") == 1
    assert "t.a (first)" in text
    assert "also: t.b" in text


def test_ratio_is_truncated_never_rounded() -> None:
    grey = (119, 119, 119)
    ratio = contrast_ratio(grey, (255, 255, 255))
    assert f"{ratio:.2f}" == "4.48"  # rounding would show 4.48; truncation must show 4.47
    finding = replace(_finding("t.x", "x", ("ui.background",)), fg_hex="#777777", bg_hex="#FFFFFF", ratio=ratio)
    tokens = format_report(ThemeReport(theme="nord", checked=1, findings=(finding,), errors=())).split()
    assert format_ratio(ratio) == "4.47"
    assert "4.47" in tokens
    assert "4.48" not in tokens


def test_two_files_with_the_same_name_are_rejected(tmp_path: Path) -> None:
    first = tmp_path / "a" / "mine.toml"
    second = tmp_path / "b" / "mine.toml"
    for path in (first, second):
        path.parent.mkdir()
        path.write_text(MY_BLUE)
    code, out, err = _run([str(first), str(second)], tmp_path / "themes")
    assert code == 2
    assert out == ""
    assert "same name 'mine'" in err


def test_main_runs_the_check_before_any_app_is_created(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def _no_app(*_: object, **__: object) -> None:
        msg = "the app must not be constructed"
        raise AssertionError(msg)

    monkeypatch.setattr(main_module, "NovaNavigator", _no_app)
    monkeypatch.setattr(main_module, "app_config_dir", lambda: tmp_path)
    code = main_module.main(["--check-themes", "nord"])
    assert code == 1  # nord has the temporary ACT10 findings in contrast_expected.py


def test_main_rejects_unknown_options(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main_module.main(["--nope"])
    assert exit_info.value.code == 2
    assert "--nope" in capsys.readouterr().err


def _finding(pair_id: str, element: str, keys: tuple[str, ...], source: str = "t") -> Finding:
    return Finding(
        theme="nord",
        pair_id=pair_id,
        element=element,
        kind=Kind.TEXT,
        threshold=4.5,
        ratio=1.0,
        fg_hex="#000000",
        bg_hex="#FFFFFF",
        fg_expr="$foreground",
        bg_exprs=("$background",),
        keys=keys,
        source=source,
    )


def test_pairs_with_different_keys_are_not_merged_into_one_row() -> None:
    findings = (
        _finding("dialog.warning.body", "dialog body", ("ui.foreground", "ui.warning")),
        _finding("pane.row.default.cursor-focused", "pane row", ("filetype.default", "ui.accent")),
    )
    text = format_report(ThemeReport(theme="nord", checked=2, findings=findings, errors=()))
    assert text.count("1.00") == 2
    assert "keys: ui.foreground, ui.warning" in text
    assert "keys: filetype.default, ui.accent" in text
    assert "dialog.warning.body" in text
    assert "also:" not in text


def test_merged_pairs_keep_their_element_names() -> None:
    findings = (
        _finding("t.a", "first element", ("ui.background",)),
        _finding("t.b", "second element", ("ui.background",)),
    )
    text = format_report(ThemeReport(theme="nord", checked=2, findings=findings, errors=()))
    assert text.count("1.00") == 1
    assert "t.a (first element)" in text
    assert "also: t.b (second element)" in text


def test_named_invalid_user_theme_reports_its_load_error_not_unknown(tmp_path: Path) -> None:
    user_dir = tmp_path / "themes"
    user_dir.mkdir()
    (user_dir / "bad.toml").write_text(INVALID)
    code, _, err = _run(["bad"], user_dir)
    assert code == 2
    assert "unknown theme" not in err
    assert "bad" in err
    assert "primary" in err


SAME_ACCENT = 'base = "nord"\ndark = true\n\n[ui]\nprimary = "#010203"\naccent = "#010203"\nmenu = "#010203"\nmenu-highlight = "#010203"\n'


def test_state_finding_makes_the_check_fail_and_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "same.toml"
    path.write_text(SAME_ACCENT)
    code, out, _ = _run([str(path)], tmp_path / "themes", PASSING, STATE_PAIRS)
    assert code == 1
    assert "same  FAIL" in out
    assert "State distinguishability: " in out
    assert "ACTIVE" in out
    assert "state.menu.highlight" in out
    assert "source: nova_widgets/menu/_menu.py:52 (background $primary), 55-58 (.highlight)" in out


def test_state_row_truncates_the_ratio_to_two_decimals() -> None:
    state = StateFinding(
        theme="nord",
        pair_id="state.pane.cursor-blurred",
        element="pane cursor",
        tier=Tier.WEAK,
        ratio=1.099,
        delta_e=2.0,
        state_hex="#FFFFFF",
        base_hex="#F5F5F5",
        source="t",
    )
    text = format_report(ThemeReport(theme="nord", checked=1, findings=(), errors=(), state_findings=(state,)))
    row = next(line for line in text.splitlines() if "state.pane.cursor-blurred" in line)
    assert "ratio  1.09" in row
    assert "1.10" not in text
