"""The pair table and the CSS stay in step in both directions."""

from __future__ import annotations

from fnmatch import fnmatchcase

from nova_navigator.themes.contrast_pairs import PAIRS
from tests.nova_navigator.themes.contrast_ignore import IGNORED
from tests.nova_navigator.themes.css_rules import collect_rule_ids, colour_declarations, scan_declarations

_PAIR_COVER_PATTERNS = [pattern for pair in PAIRS for pattern in pair.covers]


def _matches(rule_id: str, patterns: list[str]) -> bool:
    return any(fnmatchcase(rule_id, pattern) for pattern in patterns)


def test_scanner_flattens_nesting_comma_lists_and_comments() -> None:
    css = "Foo, Bar.x { color: red; &:focus { background: blue; } .child, .other { border: none } /* c { color: x } */ }"
    assert set(scan_declarations(css)) == {
        ("Foo", "color", "red"),
        ("Bar.x", "color", "red"),
        ("Foo:focus", "background", "blue"),
        ("Bar.x:focus", "background", "blue"),
        ("Foo .child", "border", "none"),
        ("Foo .other", "border", "none"),
        ("Bar.x .child", "border", "none"),
        ("Bar.x .other", "border", "none"),
    }


def test_scanner_filters_to_colour_properties() -> None:
    css = "A { width: 10; color: $x; text-style: bold; text-style: dim; scrollbar-size: 1 1; scrollbar-color: red; }"
    assert {(p, v) for _, p, v in colour_declarations(css)} == {("color", "$x"), ("text-style", "dim"), ("scrollbar-color", "red")}


def test_sources_are_found() -> None:
    ids = collect_rule_ids()
    assert any(rule_id.startswith("nn.tcss|") for rule_id in ids)
    assert any(rule_id.startswith("nova_widgets/menu/_menu.py:Menu|") for rule_id in ids)
    assert any(rule_id.startswith("nova_editor/") for rule_id in ids)


def test_every_colour_rule_is_covered_or_ignored() -> None:
    uncovered = [rule_id for rule_id in collect_rule_ids() if not _matches(rule_id, _PAIR_COVER_PATTERNS) and not _matches(rule_id, list(IGNORED))]
    assert uncovered == [], "colour rules with no contrast pair and no ignore reason:\n" + "\n".join(uncovered)


def test_no_stale_cover_patterns() -> None:
    ids = collect_rule_ids()
    stale = [pattern for pattern in _PAIR_COVER_PATTERNS if not any(fnmatchcase(rule_id, pattern) for rule_id in ids)]
    assert stale == [], "pair `covers` patterns that match no CSS rule:\n" + "\n".join(stale)


def test_no_stale_ignore_patterns() -> None:
    ids = collect_rule_ids()
    stale = [pattern for pattern in IGNORED if not any(fnmatchcase(rule_id, pattern) for rule_id in ids)]
    assert stale == [], "ignore patterns that match no CSS rule:\n" + "\n".join(stale)


def test_every_ignore_entry_has_a_reason() -> None:
    assert all(reason.strip() for reason in IGNORED.values())
