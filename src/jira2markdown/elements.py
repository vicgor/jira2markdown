from __future__ import annotations

import copy
import re
from typing import TYPE_CHECKING, Self

from pyparsing import Forward, MatchFirst, ParseExpression

from jira2markdown.markup.advanced import Code, Noformat, Panel
from jira2markdown.markup.base import resolve_trigger
from jira2markdown.markup.headings import Headings
from jira2markdown.markup.images import Image
from jira2markdown.markup.links import Attachment, Link, MailTo, Mention, Url
from jira2markdown.markup.lists import OrderedList, UnorderedList
from jira2markdown.markup.tables import Table
from jira2markdown.markup.text_breaks import LineBreak, Mdash, Ndash, Ruler
from jira2markdown.markup.text_effects import (
    BlockQuote,
    Bold,
    BraceEffect,
    Color,
    Emphasis,
    EscSpecialChars,
    InlineQuote,
    Monospaced,
    Quote,
    Strikethrough,
    Subscript,
    Superscript,
    Underline,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from jira2markdown.markup.base import AbstractMarkup

_DEFAULT_ELEMENTS: list[type[AbstractMarkup]] = [
    UnorderedList,
    OrderedList,
    Code,
    Noformat,
    Monospaced,
    Mention,
    MailTo,
    Attachment,
    Link,
    Url,
    Image,
    Table,
    Headings,
    Quote,
    BlockQuote,
    Panel,
    BraceEffect,
    Bold,
    Ndash,
    Mdash,
    Ruler,
    Strikethrough,
    Underline,
    Emphasis,
    InlineQuote,
    Superscript,
    Subscript,
    Color,
    LineBreak,
    EscSpecialChars,
]


class MarkupElements:
    """Ordered, typed container for markup element classes."""

    def __init__(self, elements: list[type[AbstractMarkup]] | None = None) -> None:
        self._elements: list[type[AbstractMarkup]] = list(elements or _DEFAULT_ELEMENTS)

    def copy(self) -> Self:
        """A copy of the same type whose element list can change independently."""
        clone = copy.copy(self)
        clone._elements = list(self._elements)
        return clone

    def __iter__(self) -> Iterator[type[AbstractMarkup]]:
        return iter(self._elements)

    def __len__(self) -> int:
        return len(self._elements)

    def _index(self, element: type[AbstractMarkup]) -> int:
        try:
            return self._elements.index(element)
        except ValueError:
            raise ValueError(f"{element.__name__} is not in the elements list") from None

    def insert_before(
        self,
        element: type[AbstractMarkup],
        new_element: type[AbstractMarkup],
    ) -> None:
        """Insert ``new_element`` right before ``element``, so it is tried first.

        Elements are tried in order and the first match wins: an element whose
        syntax starts like an existing one (``[`` of ``Link``, ``{`` of the
        blocks) must come before it, or it never matches.

        The list does not check for duplicates: inserting an element that is
        already in it adds a second entry, and only the first one can match.
        Raises ``ValueError`` if ``element`` is not in the list.
        """
        self._elements.insert(self._index(element), new_element)

    def insert_after(
        self,
        element: type[AbstractMarkup],
        new_element: type[AbstractMarkup],
    ) -> None:
        """Insert ``new_element`` right after ``element``, so it is tried next.

        Like :meth:`insert_before`, it does not check for duplicates and raises
        ``ValueError`` if ``element`` is not in the list.
        """
        self._elements.insert(self._index(element) + 1, new_element)

    def replace(
        self,
        old_element: type[AbstractMarkup],
        new_element: type[AbstractMarkup],
    ) -> None:
        """Put ``new_element`` in the place of ``old_element``.

        Raises ``ValueError`` if ``old_element`` is not in the list.
        """
        self._elements[self._index(old_element)] = new_element

    def remove(self, element: type[AbstractMarkup]) -> None:
        """Remove the first occurrence of ``element``.

        Raises ``ValueError`` if ``element`` is not in the list.
        """
        del self._elements[self._index(element)]

    def expr(
        self,
        inline_markup: Forward,
        markup: Forward,
        usernames: dict[str, str],
        elements: Iterable[type[AbstractMarkup]],
    ) -> ParseExpression:
        return MatchFirst(
            [element(inline_markup=inline_markup, markup=markup, usernames=usernames).expr for element in elements],
        )

    def trigger_pattern(self) -> re.Pattern[str] | None:
        """Regex that finds every place where some element could match.

        Returns ``None`` when the shortcut is not safe: an element has no
        trigger of its own, or a subclass overrides :meth:`expr`.
        """
        if type(self).expr is not MarkupElements.expr:
            return None
        patterns = []
        for element in self._elements:
            pattern = resolve_trigger(element)
            if pattern is None:
                return None
            patterns.append(_checked_trigger(element, pattern))
        if not patterns:
            return None
        return re.compile("|".join(patterns))


def _checked_trigger(element: type[AbstractMarkup], pattern: str) -> str:
    """Wrap a trigger for joining; name the element if the regex is unusable."""
    try:
        re.compile(pattern)
    except re.error as exc:
        msg = f"{element.__name__}.trigger() is not a valid regex: {exc}"
        raise ValueError(msg) from exc
    wrapped = f"(?:{pattern})"
    try:
        re.compile(wrapped)
    except re.error as exc:
        # Triggers are joined into one regex: global flags such as "(?i)" are
        # only allowed at its very start. Scoped flags "(?i:...)" work.
        msg = (
            f"{element.__name__}.trigger() cannot be combined with other triggers: {exc}. "
            'Use scoped inline flags, e.g. "(?i:foo)" instead of "(?i)foo".'
        )
        raise ValueError(msg) from exc
    return wrapped
