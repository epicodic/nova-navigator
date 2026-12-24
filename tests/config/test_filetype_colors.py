from __future__ import annotations

from nova_navigator.config.filetype_colors import FileTypeColorResolver

VARS = {"ft-archive": "#112233", "ft-default": "#aaaaaa", "accent": "#445566", "bad": "auto 87%"}


def _resolve(
    resolver: FileTypeColorResolver,
    spec: str | None,
    theme: str = "t1",
    section: str = "archives",
) -> str | None:
    return resolver.resolve(section, spec, theme, lambda: VARS)


def test_none_and_hex_pass_through() -> None:
    resolver = FileTypeColorResolver()
    assert _resolve(resolver, None) is None
    assert _resolve(resolver, "#FF0000") == "#FF0000"
    assert _resolve(resolver, "red") == "red"
    assert resolver.drain_notices() == []


def test_filetype_key_is_looked_up_first_then_plain_variable() -> None:
    resolver = FileTypeColorResolver()
    assert _resolve(resolver, "$archive") == "#112233"
    assert _resolve(resolver, "$accent") == "#445566"


def test_unknown_name_falls_back_to_default_and_reports_once_per_section_and_spec() -> None:
    resolver = FileTypeColorResolver()
    assert _resolve(resolver, "$nope") == "#aaaaaa"
    assert _resolve(resolver, "$nope") == "#aaaaaa"
    assert _resolve(resolver, "$nope", theme="t2") == "#aaaaaa"
    notices = resolver.drain_notices()
    assert len(notices) == 1
    assert "[archives]" in notices[0]
    assert "$nope" in notices[0]
    assert resolver.drain_notices() == []
    _resolve(resolver, "$nope", section="pdf")
    assert len(resolver.drain_notices()) == 1


def test_unparsable_variable_and_malformed_reference_are_unknown() -> None:
    resolver = FileTypeColorResolver()
    assert _resolve(resolver, "$bad") == "#aaaaaa"
    assert _resolve(resolver, "$") == "#aaaaaa"
    assert len(resolver.drain_notices()) == 2


def test_unknown_without_default_variable_gives_none() -> None:
    resolver = FileTypeColorResolver()
    assert resolver.resolve("pdf", "$nope", "t1", dict) is None


def test_cache_is_per_theme_name() -> None:
    resolver = FileTypeColorResolver()
    calls: list[str] = []

    def variables_a() -> dict[str, str]:
        calls.append("a")
        return {"ft-archive": "#010101"}

    def variables_b() -> dict[str, str]:
        calls.append("b")
        return {"ft-archive": "#020202"}

    assert resolver.resolve("archives", "$archive", "a", variables_a) == "#010101"
    assert resolver.resolve("archives", "$archive", "a", variables_a) == "#010101"
    assert resolver.resolve("archives", "$archive", "b", variables_b) == "#020202"
    assert calls == ["a", "b"]
