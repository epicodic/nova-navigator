from collections.abc import Callable
from pathlib import Path

from nova_widgets.theme.loader import load_themes, shipped_themes_dir

Complete = Callable[..., dict[str, dict[str, str]]]
Render = Callable[..., str]


def _write(directory: Path, name: str, text: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_valid_theme_loads(tmp_path: Path, complete: Complete, render: Render) -> None:
    _write(tmp_path, "mine", render(complete()))
    result = load_themes([tmp_path])
    assert result.errors == []
    theme = result.themes["mine"]
    assert theme.name == "mine"
    assert theme.dark is True
    assert theme.ui["primary"] == "#102030"
    assert set(theme.terminal) == set(complete()["terminal"])


def test_any_non_empty_stem_is_a_name(tmp_path: Path, complete: Complete, render: Render) -> None:
    _write(tmp_path, "My Theme.v2", render(complete()))
    (tmp_path / ".toml").write_text(render(complete()), encoding="utf-8")
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    (tmp_path / "sub.toml.d").mkdir()
    result = load_themes([tmp_path])
    assert list(result.themes) == ["My Theme.v2"]
    assert result.errors == []


def test_toml_syntax_error_names_file(tmp_path: Path) -> None:
    path = _write(tmp_path, "broken", "[ui\n")
    result = load_themes([tmp_path])
    assert result.themes == {}
    [error] = result.errors
    assert error.source == str(path)
    assert "TOML syntax error" in error.message
    assert str(path) in str(error)


def test_unknown_top_level_key(tmp_path: Path, complete: Complete, render: Render) -> None:
    path = _write(tmp_path, "t", "wat = 1\n" + render(complete()))
    [error] = load_themes([tmp_path]).errors
    assert error.key == "wat"
    assert error.section is None
    assert error.source == str(path)


def test_unknown_section_and_unknown_key(tmp_path: Path, complete: Complete, render: Render) -> None:
    sections = complete()
    sections["ui"]["primarry"] = "#ffffff"
    sections["nope"] = {"a": "#ffffff"}
    _write(tmp_path, "t", render(sections))
    errors = load_themes([tmp_path]).errors
    assert {(e.section, e.key) for e in errors} == {("ui", "primarry"), (None, "nope")}


def test_unparsable_color_names_section_and_key(tmp_path: Path, complete: Complete, render: Render) -> None:
    sections = complete()
    sections["ui"]["primary"] = "garbage"
    sections["terminal"]["red"] = "ansi_red"
    sections["syntax"]["comment"] = "#aabbcc80"
    _write(tmp_path, "t", render(sections))
    result = load_themes([tmp_path])
    assert result.themes == {}
    assert {(e.section, e.key) for e in result.errors} == {("ui", "primary"), ("terminal", "red"), ("syntax", "comment")}
    assert any("garbage" in e.message for e in result.errors)


def test_non_string_color_and_bad_base_and_dark_types(tmp_path: Path, complete: Complete, render: Render) -> None:
    text = render(complete(), dark=None).replace('primary = "#102030"', "primary = 5")
    _write(tmp_path, "a", 'base = ""\ndark = "yes"\n' + text)
    keys = {e.key for e in load_themes([tmp_path]).errors}
    assert keys == {"base", "dark", "primary"}


def test_unknown_base(tmp_path: Path, render: Render) -> None:
    path = _write(tmp_path, "t", render({}, base="ghost"))
    [error] = load_themes([tmp_path]).errors
    assert error.key == "base"
    assert "unknown base 'ghost'" in error.message
    assert error.source == str(path)


def test_missing_required_colors_one_error_per_key(tmp_path: Path, complete: Complete, render: Render) -> None:
    sections = complete()
    del sections["ui"]["primary"]
    del sections["terminal"]["red"]
    _write(tmp_path, "t", render(sections))
    result = load_themes([tmp_path])
    assert result.themes == {}
    assert {(e.section, e.key) for e in result.errors} == {("ui", "primary"), ("terminal", "red")}
    assert all("missing required color" in e.message for e in result.errors)


def test_missing_dark(tmp_path: Path, complete: Complete, render: Render) -> None:
    _write(tmp_path, "t", render(complete(), dark=None))
    [error] = load_themes([tmp_path]).errors
    assert error.key == "dark"


def test_no_base_theme_must_be_complete(tmp_path: Path, render: Render) -> None:
    path = _write(tmp_path, "t", render({"ui": {"background": "#000000"}}))
    result = load_themes([tmp_path])
    assert result.themes == {}
    assert {e.source for e in result.errors} == {str(path)}
    assert (str(path), "missing required color 'ui.primary'") in {(e.source, e.message) for e in result.errors}


def test_base_overrides_only_given_keys(tmp_path: Path, complete: Complete, render: Render) -> None:
    _write(tmp_path, "nord", render(complete("#112233")))
    _write(tmp_path, "child", render({"ui": {"background": "#000000"}}, base="nord", dark=None))
    result = load_themes([tmp_path])
    assert result.errors == []
    parent, child = result.themes["nord"], result.themes["child"]
    assert child.ui == {**parent.ui, "background": "#000000"}
    assert child.filetype == parent.filetype
    assert child.terminal == parent.terminal
    assert child.syntax == parent.syntax
    assert child.dark == parent.dark


def test_dark_is_inherited_and_overridable(tmp_path: Path, complete: Complete, render: Render) -> None:
    _write(tmp_path, "a", render(complete(), dark=False))
    _write(tmp_path, "b", render({}, base="a", dark=None))
    _write(tmp_path, "c", render({}, base="a", dark=True))
    themes = load_themes([tmp_path]).themes
    assert themes["b"].dark is False
    assert themes["c"].dark is True


def test_user_on_user_base_across_sources(tmp_path: Path, complete: Complete, render: Render) -> None:
    shipped, user = tmp_path / "shipped", tmp_path / "user"
    _write(shipped, "a", render(complete("#111111")))
    _write(user, "b", render({"ui": {"primary": "#222222"}}, base="a", dark=None))
    _write(user, "c", render({"ui": {"accent": "#333333"}}, base="b", dark=None))
    result = load_themes([shipped, user])
    assert result.errors == []
    assert result.themes["c"].ui["primary"] == "#222222"
    assert result.themes["c"].ui["accent"] == "#333333"
    assert result.themes["c"].ui["error"] == "#111111"
    assert list(result.themes) == ["a", "b", "c"]


def test_self_base_is_a_cycle(tmp_path: Path, render: Render) -> None:
    _write(tmp_path, "a", render({}, base="a"))
    result = load_themes([tmp_path])
    assert result.themes == {}
    [error] = result.errors
    assert "base cycle: a -> a" in error.message


def test_cycle_invalidates_every_member_and_dependants(tmp_path: Path, render: Render) -> None:
    _write(tmp_path, "a", render({}, base="b"))
    _write(tmp_path, "b", render({}, base="c"))
    _write(tmp_path, "c", render({}, base="a"))
    _write(tmp_path, "d", render({}, base="a"))
    result = load_themes([tmp_path])
    assert result.themes == {}
    by_name = {e.name: e for e in result.errors}
    assert set(by_name) == {"a", "b", "c", "d"}
    for name in ("a", "b", "c"):
        assert "base cycle" in by_name[name].message
    assert "not available" in by_name["d"].message


def test_dependant_of_invalid_base_reports_not_available(tmp_path: Path, render: Render) -> None:
    _write(tmp_path, "a", render({}, base="ghost"))
    _write(tmp_path, "b", render({}, base="a"))
    result = load_themes([tmp_path])
    messages = {e.name: e.message for e in result.errors}
    assert "unknown base 'ghost'" in messages["a"]
    assert "base 'a' is not available" in messages["b"]


def test_base_with_unparsable_file_is_not_available(tmp_path: Path, render: Render) -> None:
    broken = _write(tmp_path, "a", "[ui\n")
    child = _write(tmp_path, "b", render({}, base="a"))
    result = load_themes([tmp_path])
    assert result.themes == {}
    by_name = {e.name: e for e in result.errors}
    assert set(by_name) == {"a", "b"}
    assert by_name["a"].source == str(broken)
    assert "TOML syntax error" in by_name["a"].message
    assert by_name["b"].source == str(child)
    assert by_name["b"].message == "base 'a' is not available"


def test_later_source_replaces_same_name(tmp_path: Path, complete: Complete, render: Render) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    _write(first, "a", render(complete("#111111")))
    _write(second, "a", render(complete("#222222")))
    result = load_themes([first, second])
    assert result.errors == []
    assert result.themes["a"].ui["primary"] == "#222222"


def test_invalid_override_keeps_earlier(tmp_path: Path, complete: Complete, render: Render) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    _write(first, "a", render(complete("#111111")))
    bad = _write(second, "a", render({"ui": {"primary": "garbage"}}))
    result = load_themes([first, second])
    assert result.themes["a"].ui["primary"] == "#111111"
    [error] = result.errors
    assert error.source == str(bad)


def test_override_with_unknown_base_keeps_earlier(tmp_path: Path, complete: Complete, render: Render) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    _write(first, "a", render(complete("#111111")))
    _write(second, "a", render({}, base="ghost"))
    result = load_themes([first, second])
    assert result.themes["a"].ui["primary"] == "#111111"
    assert len(result.errors) == 1


def test_dependant_survives_when_its_base_falls_back(tmp_path: Path, complete: Complete, render: Render) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    _write(first, "a", render(complete("#111111")))
    _write(first, "b", render({"ui": {"accent": "#333333"}}, base="a", dark=None))
    _write(second, "a", render({}, base="ghost"))
    result = load_themes([first, second])
    assert "b" in result.themes
    assert result.themes["b"].ui["primary"] == "#111111"
    assert len(result.errors) == 1


def test_unreadable_source_directory_is_an_error(tmp_path: Path) -> None:
    result = load_themes([tmp_path / "missing"])
    assert result.themes == {}
    [error] = result.errors
    assert str(tmp_path / "missing") in str(error)


def test_shipped_themes_dir_is_named_themes() -> None:
    assert shipped_themes_dir().name == "themes"


def test_border_blurred_is_an_optional_ui_color(tmp_path: Path, complete: Complete, render: Render) -> None:
    sections = complete()
    sections["ui"]["border-blurred"] = "#808080"
    _write(tmp_path, "t", render(sections))
    result = load_themes([tmp_path])
    assert result.errors == []
    assert result.themes["t"].ui["border-blurred"] == "#808080"


def test_border_blurred_absent_is_allowed(tmp_path: Path, complete: Complete, render: Render) -> None:
    _write(tmp_path, "t", render(complete()))
    result = load_themes([tmp_path])
    assert result.errors == []
    assert "border-blurred" not in result.themes["t"].ui


def test_border_blurred_invalid_color_is_reported(tmp_path: Path, complete: Complete, render: Render) -> None:
    sections = complete()
    sections["ui"]["border-blurred"] = "grey-ish"
    _write(tmp_path, "t", render(sections))
    [error] = load_themes([tmp_path]).errors
    assert error.section == "ui"
    assert error.key == "border-blurred"
