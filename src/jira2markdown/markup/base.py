from __future__ import annotations

import re
from abc import ABC, abstractmethod
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Protocol, TypedDict

from pyparsing import ParserElement, Regex, Suppress

if TYPE_CHECKING:
    from collections.abc import Iterator

    from pyparsing import Forward


class MarkupContext(TypedDict):
    inline_markup: Forward
    markup: Forward
    usernames: dict[str, str]


class ResettableState(Protocol):
    """Mutable parse state that must start clean on every ``convert()`` call."""

    def reset(self) -> None: ...


_collected_states: ContextVar[list[ResettableState] | None] = ContextVar("_collected_states", default=None)


def track_state(state: ResettableState) -> None:
    """Register parse state created while a grammar is being built.

    A cached grammar is reused across ``convert()`` calls, so any state an
    element keeps between parse steps is reset before each call.

    Only calls made while the grammar is being built (from an element's
    ``__init__`` or ``expr``) are collected. Outside of that, e.g. for state
    created lazily inside ``action``, the call is silently ignored and the
    state is not reset.
    """
    collected = _collected_states.get()
    if collected is not None:
        collected.append(state)


@contextmanager
def collect_states() -> Iterator[list[ResettableState]]:
    """Collect every state passed to :func:`track_state` inside the block."""
    states: list[ResettableState] = []
    token = _collected_states.set(states)
    try:
        yield states
    finally:
        _collected_states.reset(token)


class AbstractMarkup(ABC):
    is_inline_element: bool = True

    def __init__(
        self,
        inline_markup: Forward,
        markup: Forward,
        usernames: dict[str, str] | None = None,
    ) -> None:
        self.inline_markup = inline_markup
        self.markup = markup
        self.usernames: dict[str, str] = usernames or {}
        self.init_kwargs: MarkupContext = {
            "inline_markup": inline_markup,
            "markup": markup,
            "usernames": self.usernames,
        }

    @classmethod
    def trigger(cls) -> str | None:
        """Regex that matches wherever this element could start a match.

        It is a necessary condition, not an exact one: if it finds nothing in
        the text, the element cannot match anywhere. ``convert()`` returns text
        unchanged when no element's trigger matches, without running the parser.

        ``None`` (the default) means "unknown" and disables that shortcut for
        any element list that contains this element. Override ``trigger``
        together with ``__init__``, ``expr`` or ``get_ignore_expr``: a trigger
        inherited from a class above the one that defines the grammar is not
        used.
        """
        return None

    @property
    @abstractmethod
    def expr(self) -> ParserElement: ...


def not_preceded_by_word() -> ParserElement:
    """At the start of the text or after a non-word character (zero-width).

    Same as ``StringStart() | PrecededBy(Regex(r"\\W"), retreat=1)``, but as a
    regex lookbehind: ``PrecededBy`` of an expression that is not fixed-length
    rebuilds an expression on every attempt, which took ~45 % of the parse
    time (#32). ``Regex.parseImpl`` matches at ``loc`` in the whole string, so
    the lookbehind sees the text before it.
    """
    return Suppress(Regex(r"(?<!\w)"))


def not_followed_by_word() -> ParserElement:
    """At the end of the text or before a non-word character (zero-width)."""
    return Suppress(Regex(r"(?!\w)"))


def preceded_by_one_of(chars: str) -> ParserElement:
    """At the start of the text or after one of ``chars`` (zero-width)."""
    char_class = "".join(re.escape(c) for c in chars)
    return Suppress(Regex(rf"(?<![^{char_class}])"))


_DESTINATION_SPECIAL = frozenset(" \t()<>")


def link_destination(target: str) -> str:
    """Return ``target`` as a Markdown link destination.

    A plain destination ends at whitespace and must have balanced parentheses,
    so file names such as ``report (2).xlsx`` break the link. Such targets are
    wrapped in ``<...>`` (CommonMark), with ``\\``, ``<`` and ``>`` escaped
    inside (a trailing backslash would otherwise escape the closing ``>``).
    """
    if not _DESTINATION_SPECIAL.intersection(target):
        return target
    escaped = target.replace("\\", "\\\\").replace("<", "\\<").replace(">", "\\>")
    return f"<{escaped}>"


# Members that shape what an element matches. ``__init__`` counts too: list
# elements pass their bullet tokens to the base class through it.
_GRAMMAR_ATTRS = ("__init__", "expr", "get_ignore_expr")


def resolve_trigger(element: type[AbstractMarkup]) -> str | None:
    """Return the element's trigger if it is defined for its own grammar."""
    mro = element.__mro__

    def defined_at(name: str) -> int:
        return next((i for i, klass in enumerate(mro) if name in vars(klass)), len(mro))

    grammar_at = min(defined_at(name) for name in _GRAMMAR_ATTRS)
    if defined_at("trigger") > grammar_at:
        return None
    return element.trigger()
