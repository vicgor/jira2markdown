from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pyparsing import Forward, ParserElement

from jira2markdown.elements import MarkupElements
from jira2markdown.markup.base import collect_states, usernames_scope

if TYPE_CHECKING:
    from jira2markdown.markup.base import AbstractMarkup, ResettableState

ParserElement.set_default_whitespace_chars("")

#: How many distinct element lists keep their grammars.
GRAMMAR_CACHE_SIZE = 32
#: How many idle grammars each element list keeps for concurrent calls.
GRAMMAR_POOL_SIZE = 4

_CacheKey = tuple[type, tuple["type[AbstractMarkup]", ...]]


@dataclass
class _Grammar:
    markup: Forward
    # Parse state (list indentation, track_state()) lives in the grammar.
    states: list[ResettableState]


def _build_grammar(elements: MarkupElements, usernames: dict[str, str] | None = None) -> _Grammar:
    usernames = usernames or {}
    with usernames_scope(None), collect_states() as states:
        inline_markup = Forward()
        markup = Forward()

        inline_markup <<= elements.expr(
            inline_markup,
            markup,
            usernames,
            filter(lambda e: e.is_inline_element, elements),
        )
        markup <<= elements.expr(inline_markup, markup, usernames, elements)

    return _Grammar(markup=markup, states=states)


class _GrammarPool:
    """Grammars for one element list, each used by one ``convert()`` at a time.

    A grammar keeps parse state, and pyparsing itself is not thread-safe (a
    parse action's arity is detected on its first call). So a call takes a
    grammar for itself instead of sharing one under a lock (#36): concurrent
    and nested calls each get their own, building a new one (~60 ms) when
    none is idle.
    """

    def __init__(self, elements: MarkupElements) -> None:
        # A copy: the caller's list may change later, giving a new cache key.
        self.elements = elements.copy()
        self.trigger = elements.trigger_pattern()
        self._idle: list[_Grammar] = []
        self._lock = threading.Lock()

    def acquire(self) -> _Grammar:
        with self._lock:
            if self._idle:
                return self._idle.pop()
        return _build_grammar(self.elements)

    def release(self, grammar: _Grammar) -> None:
        with self._lock:
            if len(self._idle) < GRAMMAR_POOL_SIZE:
                self._idle.append(grammar)


_cache: OrderedDict[_CacheKey, _GrammarPool] = OrderedDict()
_cache_lock = threading.Lock()


def _get_pool(elements: MarkupElements) -> _GrammarPool:
    key: _CacheKey = (type(elements), tuple(elements))
    with _cache_lock:
        pool = _cache.get(key)
        if pool is None:
            pool = _cache[key] = _GrammarPool(elements)
        _cache.move_to_end(key)
        while len(_cache) > GRAMMAR_CACHE_SIZE:
            _cache.popitem(last=False)
        return pool


def _is_cacheable(elements: MarkupElements) -> bool:
    """A subclass overriding ``expr`` may build its grammar from instance
    attributes the cache key does not see, so such lists are never cached."""
    return type(elements).expr is MarkupElements.expr


def clear_cache() -> None:
    """Drop all cached grammars (e.g. after changing an element class in place)."""
    with _cache_lock:
        _cache.clear()


def convert(text: str, usernames: dict[str, str] | None = None, elements: MarkupElements | None = None) -> str:
    elements = elements or MarkupElements()
    # Without usernames for this call, elements keep the ones they were built
    # with: a MarkupElements subclass or an element may pass its own.
    call_usernames = usernames or None

    if not _is_cacheable(elements):
        # Same as 0.7.0: a fresh grammar (and fresh element state) per call.
        grammar = _build_grammar(elements, usernames)
        with usernames_scope(call_usernames):
            return grammar.markup.transform_string(text)

    pool = _get_pool(elements)

    # No element can match anywhere: the parser would return the text as is.
    if pool.trigger is not None and pool.trigger.search(text) is None:
        return text

    grammar = pool.acquire()
    try:
        for state in grammar.states:
            state.reset()
        with usernames_scope(call_usernames):
            return grammar.markup.transform_string(text)
    finally:
        pool.release(grammar)
