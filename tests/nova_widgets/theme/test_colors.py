import pytest

from nova_widgets.theme.colors import ColorError, parse_color


@pytest.mark.parametrize(
    ("text", "expected"),
    [("#abc", "#AABBCC"), ("#aabbcc", "#AABBCC"), ("#AABBCC", "#AABBCC"), ("red", "#FF0000"), ("rgb(1, 2, 3)", "#010203")],
)
def test_parse_color_normalises(text: str, expected: str) -> None:
    assert parse_color(text) == expected


@pytest.mark.parametrize("text", ["garbage", "", "#12", "ansi_red", "#aabbcc80", "rgba(1, 2, 3, 0.5)"])
def test_parse_color_rejects(text: str) -> None:
    with pytest.raises(ColorError):
        parse_color(text)


@pytest.mark.parametrize("value", [1, None, True, ["#fff"]])
def test_parse_color_rejects_non_string(value: object) -> None:
    with pytest.raises(ColorError):
        parse_color(value)


def test_error_message_contains_offending_text() -> None:
    with pytest.raises(ColorError, match="garbage"):
        parse_color("garbage")
