import pytest
from pyparsing import Literal, ParserElement

from jira2markdown.markup.base import (
    link_destination,
    not_followed_by_word,
    not_preceded_by_word,
    preceded_by_one_of,
)


def _starts(expr: ParserElement, text: str) -> list[int]:
    """Start positions of "x" matched by ``expr`` in ``text``."""
    # Independent of pyparsing's default whitespace (set to "" on import of the
    # parser); tabs are kept, as in transform_string().
    return [start for _, start, _ in expr.leave_whitespace().parse_with_tabs().scan_string(text)]


class TestLookarounds:
    @pytest.mark.parametrize(
        "text,expected",
        [
            ("x", [0]),
            ("ax x", [3]),
            ("(x яx _x", [1]),
            ("\tx\nx", [1, 3]),
        ],
    )
    def test_not_preceded_by_word(self, text: str, expected: list[int]) -> None:
        assert _starts(not_preceded_by_word() + Literal("x"), text) == expected

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("x", [0]),
            ("xa x", [3]),
            ("x) xя x_", [0]),
        ],
    )
    def test_not_followed_by_word(self, text: str, expected: list[int]) -> None:
        assert _starts(Literal("x") + not_followed_by_word(), text) == expected

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("x", [0]),
            ("ax x", [3]),
            ("]x [x", [4]),
            ("a\\x", [2]),
        ],
    )
    def test_preceded_by_one_of(self, text: str, expected: list[int]) -> None:
        assert _starts(preceded_by_one_of(" [\\") + Literal("x"), text) == expected

    def test_no_tokens(self) -> None:
        expr = not_preceded_by_word() + Literal("x") + not_followed_by_word()
        assert expr.parse_string("x").as_list() == ["x"]


class TestLinkDestination:
    @pytest.mark.parametrize("target", ["file.txt", "Документ.docx", "a\\b", "http://x/a?b=c"])
    def test_plain_target_is_unchanged(self, target: str) -> None:
        assert link_destination(target) == target

    @pytest.mark.parametrize(
        "target,expected",
        [
            ("a b.txt", "<a b.txt>"),
            ("a\tb.txt", "<a\tb.txt>"),
            ("report(1).pdf", "<report(1).pdf>"),
            ("a)b", "<a)b>"),
            ("a<b>.txt", r"<a\<b\>.txt>"),
            ("a b\\", r"<a b\\>"),
            ("a\\b (2)", r"<a\\b (2)>"),
        ],
    )
    def test_wrapped_target(self, target: str, expected: str) -> None:
        assert link_destination(target) == expected
