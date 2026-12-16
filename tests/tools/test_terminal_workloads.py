"""Deterministic terminal output workloads for tools.measure_terminal."""

from __future__ import annotations

import pytest

from tools._terminal_workloads import ESC, SGR_FIELDS_PER_LINE, WORKLOADS, fullscreen, plain, sgr, unicode


@pytest.mark.parametrize("name", sorted(WORKLOADS))
def test_workloads_are_deterministic(name: str) -> None:
    assert WORKLOADS[name](50) == WORKLOADS[name](50)


def test_workload_names() -> None:
    assert sorted(WORKLOADS) == ["fullscreen", "plain", "sgr", "unicode"]


def test_plain_emits_one_crlf_line_per_size_unit() -> None:
    assert plain(100).count("\r\n") == 100


def test_sgr_resets_style_after_every_field() -> None:
    assert sgr(20).count(f"{ESC}[0m") == 20 * SGR_FIELDS_PER_LINE


def test_fullscreen_homes_the_cursor_once_per_frame() -> None:
    assert fullscreen(5).count(f"{ESC}[H") == 5


def test_unicode_contains_wide_and_combining_characters() -> None:
    text = unicode(3)
    assert "日本語" in text
    assert "e\u0301" in text
