import pytest

from jira2markdown.markup.base import link_destination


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
