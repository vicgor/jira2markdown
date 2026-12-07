from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pyparsing import Forward, ParserElement

from jira2markdown.elements import MarkupElements
from jira2markdown.markup.base import collect_states

if TYPE_CHECKING:
    import re

    from jira2markdown.markup.base import AbstractMarkup, ResettableState

ParserElement.set_default_whitespace_chars("")

#: How many distinct (elements, usernames) grammars are kept.
GRAMMAR_CACHE_SIZE = 32

_CacheKey = tuple[type, tuple["type[AbstractMarkup]", ...], tuple[tuple[str, str], ...]]


@dataclass
class _Grammar:
    markup: Forward
    trigger: re.Pattern[str] | None
    states: list[ResettableState]
    # Parse state (list indentation, track_state()) lives in the grammar: one
    # parse at a time across threads. Re-entrant so that an element action can
    # call convert() with the same elements; that nested call sees depth > 0
    # and parses with a fresh grammar instead of resetting the outer state.
    lock: threading.RLock = field(default_factory=threading.RLock)
    depth: int = 0


_cache: OrderedDict[_CacheKey, _Grammar] = OrderedDict()
_cache_lock = threading.Lock()


def _build_grammar(elements: MarkupElements, usernames: dict[str, str]) -> _Grammar:
    with collect_states() as states:
        inline_markup = Forward()
        markup = Forward()

        inline_markup <<= elements.expr(
            inline_markup,
            markup,
            usernames,
            filter(lambda e: e.is_inline_element, elements),
        )
        markup <<= elements.expr(inline_markup, markup, usernames, elements)

    return _Grammar(markup=markup, trigger=elements.trigger_pattern(), states=states)


def _get_grammar(elements: MarkupElements, usernames: dict[str, str]) -> _Grammar:
    key: _CacheKey = (type(elements), tuple(elements), tuple(sorted(usernames.items())))
    with _cache_lock:
        grammar = _cache.get(key)
        if grammar is not None:
            _cache.move_to_end(key)
            return grammar

    # Build outside the lock (~60 ms) so hits for other keys are not blocked.
    # Copy: the grammar must not follow later changes to the caller's dict.
    built = _build_grammar(elements, dict(usernames))

    with _cache_lock:
        # Another thread may have built the same key meanwhile: keep the first.
        grammar = _cache.setdefault(key, built)
        _cache.move_to_end(key)
        while len(_cache) > GRAMMAR_CACHE_SIZE:
            _cache.popitem(last=False)
        return grammar


def _is_cacheable(elements: MarkupElements) -> bool:
    """A subclass overriding ``expr`` may build its grammar from instance
    attributes the cache key does not see, so such lists are never cached."""
    return type(elements).expr is MarkupElements.expr


def clear_cache() -> None:
    """Drop all cached grammars (e.g. after changing an element class in place)."""
    with _cache_lock:
        _cache.clear()


def convert(text: str, usernames: dict[str, str] | None = None, elements: MarkupElements | None = None) -> str:
    usernames = usernames or {}
    elements = elements or MarkupElements()

    if not _is_cacheable(elements):
        # Same as 0.7.0: a fresh grammar (and fresh element state) per call.
        return _build_grammar(elements, dict(usernames)).markup.transform_string(text)

    grammar = _get_grammar(elements, usernames)

    # No element can match anywhere: the parser would return the text as is.
    if grammar.trigger is not None and grammar.trigger.search(text) is None:
        return text

    with grammar.lock:
        if grammar.depth:
            # Nested convert() from an element action of this very grammar.
            return _build_grammar(elements, dict(usernames)).markup.transform_string(text)
        grammar.depth += 1
        try:
            for state in grammar.states:
                state.reset()
            return grammar.markup.transform_string(text)
        finally:
            grammar.depth -= 1
