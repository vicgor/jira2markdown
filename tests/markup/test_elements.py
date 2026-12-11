import pytest
from pyparsing import Forward, ParserElement, Regex

from jira2markdown import convert
from jira2markdown.elements import MarkupElements
from jira2markdown.markup.base import AbstractMarkup
from jira2markdown.markup.links import Link


def _make_stub(name: str) -> type[AbstractMarkup]:
    """Create a minimal concrete AbstractMarkup subclass for testing."""

    def expr(self: AbstractMarkup) -> ParserElement:
        return Forward()

    return type(name, (AbstractMarkup,), {"expr": property(expr)})


ElementA = _make_stub("ElementA")
ElementB = _make_stub("ElementB")
ElementC = _make_stub("ElementC")


class TestMarkupElements:
    def test_insert_after(self) -> None:
        elements = MarkupElements([ElementA, ElementB])
        elements.insert_after(ElementA, ElementC)
        assert list(elements) == [ElementA, ElementC, ElementB]

    def test_insert_before(self) -> None:
        elements = MarkupElements([ElementA, ElementB])
        elements.insert_before(ElementB, ElementC)
        assert list(elements) == [ElementA, ElementC, ElementB]

    def test_insert_before_first(self) -> None:
        elements = MarkupElements([ElementA, ElementB])
        elements.insert_before(ElementA, ElementC)
        assert list(elements) == [ElementC, ElementA, ElementB]

    @pytest.mark.parametrize("method", ["insert_before", "insert_after", "replace"])
    def test_unknown_element_raises(self, method: str) -> None:
        elements = MarkupElements([ElementA])
        with pytest.raises(ValueError, match="ElementB is not in the elements list"):
            getattr(elements, method)(ElementB, ElementC)
        assert list(elements) == [ElementA]

    def test_insert_before_takes_priority(self) -> None:
        # Issue #37: an element with "[" syntax placed after Link never matches.
        class Ticket(AbstractMarkup):
            @classmethod
            def trigger(cls) -> str:
                return r"\[[A-Z]+-\d+\]"

            @property
            def expr(self) -> ParserElement:
                return Regex(r"\[(?P<key>[A-Z]+-\d+)\]").set_parse_action(
                    lambda t: f"[{t.key}](https://jira/browse/{t.key})"
                )

        late = MarkupElements()
        late.insert_after(Link, Ticket)
        assert convert("see [ABC-12]", elements=late) == "see [ABC-12]"

        early = MarkupElements()
        early.insert_before(Link, Ticket)
        assert convert("see [ABC-12] and [x|http://y]", elements=early) == (
            "see [ABC-12](https://jira/browse/ABC-12) and [x](http://y)"
        )

    def test_replace(self) -> None:
        elements = MarkupElements([ElementA, ElementB])
        elements.replace(ElementB, ElementC)
        assert list(elements) == [ElementA, ElementC]

    def test_remove(self) -> None:
        elements = MarkupElements([ElementA, ElementB, ElementC])
        elements.remove(ElementB)
        assert list(elements) == [ElementA, ElementC]

    def test_remove_first(self) -> None:
        elements = MarkupElements([ElementA, ElementB])
        elements.remove(ElementA)
        assert list(elements) == [ElementB]

    def test_remove_last(self) -> None:
        elements = MarkupElements([ElementA, ElementB])
        elements.remove(ElementB)
        assert list(elements) == [ElementA]

    def test_remove_unknown_raises(self) -> None:
        elements = MarkupElements([ElementA])
        with pytest.raises(ValueError, match="ElementC"):
            elements.remove(ElementC)

    def test_len(self) -> None:
        elements = MarkupElements([ElementA, ElementB])
        assert len(elements) == 2

    def test_default_elements_nonempty(self) -> None:
        elements = MarkupElements()
        assert len(elements) > 0

    def test_iter(self) -> None:
        elements = MarkupElements([ElementA, ElementB])
        assert list(elements) == [ElementA, ElementB]
