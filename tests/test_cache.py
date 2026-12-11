"""Grammar cache and plain-text fast path of convert()."""

from __future__ import annotations

import random
import threading
from typing import TYPE_CHECKING

import pytest
from pyparsing import Forward, Literal, ParseExpression, ParserElement, ParseResults

from jira2markdown import MarkupElements, convert
from jira2markdown import parser as parser_module
from jira2markdown.markup.advanced import Code
from jira2markdown.markup.base import AbstractMarkup, resolve_trigger, track_state, usernames_scope
from jira2markdown.markup.links import Mention
from jira2markdown.markup.lists import List, UnorderedList
from jira2markdown.markup.text_effects import Bold

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator


def slow_convert(text: str) -> str:
    """convert() on the cached default grammar, always through the parser."""
    pool = parser_module._get_pool(MarkupElements())
    grammar = pool.acquire()
    try:
        for state in grammar.states:
            state.reset()
        return grammar.markup.transform_string(text)
    finally:
        pool.release(grammar)


def fresh_convert(text: str, usernames: dict[str, str] | None = None, elements: MarkupElements | None = None) -> str:
    """convert() as it was before the cache: a new grammar for every call."""
    grammar = parser_module._build_grammar(elements or MarkupElements(), dict(usernames or {}))
    return grammar.markup.transform_string(text)


@pytest.fixture(autouse=True)
def _clean_cache() -> Iterator[None]:
    parser_module.clear_cache()
    yield
    parser_module.clear_cache()


CORPUS = [
    "h2. Section\nBug *#1* see [docs|https://example.com] cc [~ivan] -strike- {{code}}\nline two",
    "{panel:title=Careful}warn{panel}\n* level 1\n** level 2\n*** level 3\n# first\n# second",
    "{code:sql}SELECT 1;{code}\n||H0||H1||\n|a|*b*|\n{quote}quoted{quote}\n!img.png|thumbnail!",
    "# one\n## two\n### three\n## two again\n# one again\n\n* a\n** b\n*** c",
    "* a\n** b\n*** c\n\n# x\n#* y\n#** z",
    "*** starts deep\n* back to one",
    "- dash item\n-- nested dash\n--- deeper",
    "text with -- ndash and --- mdash\n----\nafter ruler",
    "{color:red}red{color} +under+ ??cite?? ^sup^ ~sub~ \\\\ break",
    "[^attachment.txt] [mailto:a@b.c] [~accountid:abc-123]",
    "",
    "plain text only",
]


class TestGrammarCache:
    def test_grammar_is_built_once(self) -> None:
        elements = MarkupElements()
        convert("*a*", elements=elements)
        pool = parser_module._get_pool(elements)
        assert len(pool._idle) == 1
        first = pool._idle[0]
        convert("*b*", elements=elements)
        assert parser_module._get_pool(elements) is pool
        assert pool._idle == [first]

    @pytest.mark.parametrize("text", CORPUS)
    def test_cached_equals_fresh(self, text: str) -> None:
        assert convert(text) == fresh_convert(text)

    def test_list_state_reset_on_reused_grammar(self) -> None:
        assert convert("* a") == "- a"
        pool = parser_module._get_pool(MarkupElements())
        grammar = pool.acquire()
        assert grammar.states, "list indent states must be collected"
        for state in grammar.states:
            state.indent = 5  # type: ignore[attr-defined]
        pool.release(grammar)
        assert convert("* a\n** b") == fresh_convert("* a\n** b")
        assert pool._idle == [grammar]

    def test_elements_subclass_with_own_usernames(self) -> None:
        class OwnNames(MarkupElements):
            def expr(
                self,
                inline_markup: Forward,
                markup: Forward,
                usernames: dict[str, str],
                elements: Iterable[type[AbstractMarkup]],
            ) -> ParseExpression:
                return super().expr(inline_markup, markup, {"a": "Alice"}, elements)

        assert convert("[~a]", elements=OwnNames()) == "@Alice"
        # usernames given to the call take precedence
        assert convert("[~a]", usernames={"a": "Bob"}, elements=OwnNames()) == "@Bob"

    def test_element_with_own_usernames(self) -> None:
        class TeamMention(Mention):
            def __init__(
                self, inline_markup: Forward, markup: Forward, usernames: dict[str, str] | None = None
            ) -> None:
                super().__init__(inline_markup=inline_markup, markup=markup, usernames={"a": "Alice"})

        elements = MarkupElements()
        elements.replace(Mention, TeamMention)
        assert convert("[~a]", elements=elements) == "@Alice"
        assert convert("[~a]", usernames={"a": "Bob"}, elements=elements) == "@Bob"
        assert convert("[~a]", elements=elements) == "@Alice"

    def test_usernames_setter_updates_init_kwargs(self) -> None:
        mention = Mention(inline_markup=Forward(), markup=Forward())
        mention.usernames = {"a": "Alice"}
        assert mention.init_kwargs["usernames"] == {"a": "Alice"}

    def test_order_independent(self) -> None:
        # List indentation is parse state kept in the grammar; a cached grammar
        # must give the same result whatever was converted before.
        expected = {text: fresh_convert(text) for text in CORPUS}
        rng = random.Random(7)
        for _ in range(5):
            order = CORPUS * 3
            rng.shuffle(order)
            for text in order:
                assert convert(text) == expected[text]

    def test_concurrent_calls_do_not_wait(self) -> None:
        # #36: a call blocked inside a parse action does not hold up others.
        entered = threading.Event()
        release = threading.Event()

        class Wait(AbstractMarkup):
            @classmethod
            def trigger(cls) -> str:
                return r"\{wait\}"

            def wait(self) -> str:
                entered.set()
                release.wait(5)
                return "waited"

            @property
            def expr(self) -> ParserElement:
                return Literal("{wait}").set_parse_action(self.wait)

        elements = MarkupElements([Wait, *MarkupElements()])
        blocked = threading.Thread(target=convert, args=("{wait}",), kwargs={"elements": elements})
        blocked.start()
        try:
            assert entered.wait(5)
            results: list[str] = []
            other = threading.Thread(target=lambda: results.append(convert("* a\n** b", elements=elements)))
            other.start()
            other.join(5)
            assert not other.is_alive(), "convert() waited for another call"
            assert results == ["- a\n  - b"]
        finally:
            release.set()
            blocked.join()

    def test_pool_is_bounded(self) -> None:
        pool = parser_module._get_pool(MarkupElements([Bold]))
        grammars = [pool.acquire() for _ in range(parser_module.GRAMMAR_POOL_SIZE + 2)]
        assert len({id(g) for g in grammars}) == len(grammars)
        for grammar in grammars:
            pool.release(grammar)
        assert len(pool._idle) == parser_module.GRAMMAR_POOL_SIZE

    def test_pool_keeps_own_copy_of_elements(self) -> None:
        elements = MarkupElements([Bold])
        pool = parser_module._get_pool(elements)
        elements.remove(Bold)
        assert list(pool.elements) == [Bold]
        assert type(pool.elements) is MarkupElements
        assert pool.acquire().markup.transform_string("*x*") == "**x**"

    def test_usernames_are_per_call(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # #35: usernames are not part of the grammar, a new dict is a cache hit.
        builds: list[MarkupElements] = []
        real_build = parser_module._build_grammar

        def counting_build(elements: MarkupElements, usernames: dict[str, str] | None = None) -> parser_module._Grammar:
            builds.append(elements)
            return real_build(elements, usernames)

        monkeypatch.setattr(parser_module, "_build_grammar", counting_build)
        assert convert("[~a]", usernames={"a": "Alice"}) == "@Alice"
        assert convert("[~a]", usernames={"a": "Bob"}) == "@Bob"
        assert convert("[~a]") == "@a"
        assert len(builds) == 1
        assert len(parser_module._cache) == 1

    def test_usernames_in_nested_markup(self) -> None:
        text = "* item [~a]\n\n|cell [~a]|\n\n{quote}[~a]{quote}\n\nh1. [~a]"
        result = convert(text, usernames={"a": "Alice"})
        assert "[~a]" not in result
        assert result.count("@Alice") == 4

    def test_usernames_outside_convert(self) -> None:
        # An element used on its own reads the usernames given to it.
        mention = Mention(inline_markup=Forward(), markup=Forward(), usernames={"a": "Alice"})
        assert mention.expr.transform_string("[~a]") == "@Alice"
        with usernames_scope({"a": "Bob"}):
            assert mention.expr.transform_string("[~a]") == "@Bob"

    def test_caller_dict_mutation_does_not_leak(self) -> None:
        names = {"a": "Alice"}
        assert convert("[~a]", usernames=names) == "@Alice"
        names["a"] = "Bob"
        assert convert("[~a]", usernames=names) == "@Bob"
        assert convert("[~a]", usernames={"a": "Alice"}) == "@Alice"

    def test_elements_mutation_builds_new_grammar(self) -> None:
        elements = MarkupElements()
        assert convert("*bold*", elements=elements) == "**bold**"
        elements.remove(Bold)
        assert convert("*bold*", elements=elements) == r"\*bold\*"

    def test_cache_is_bounded(self) -> None:
        for i in range(parser_module.GRAMMAR_CACHE_SIZE + 5):
            convert("*a*", elements=MarkupElements([Bold] * (i + 1)))
        assert len(parser_module._cache) == parser_module.GRAMMAR_CACHE_SIZE

    def test_threads(self) -> None:
        expected = {text: fresh_convert(text) for text in CORPUS}
        errors: list[str] = []

        def worker(seed: int) -> None:
            rng = random.Random(seed)
            for _ in range(40):
                text = rng.choice(CORPUS)
                result = convert(text)
                if result != expected[text]:
                    errors.append(text)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert errors == []


class TestFastPath:
    @pytest.mark.parametrize(
        "text",
        [
            "",
            "Добрый день, проверьте задачу.",
            "из-за этого кто-то ждёт",
            "Спасибо! Жду ответа!",
            "C++ и C#, версия 2.1",
            "a~b 5^2 x+y why? ok?",
            "tabs\tand\r\nwindows lines",
            "h7. not a heading",
            "a - b - c",
        ],
    )
    def test_plain_text_skips_parser(self, text: str, monkeypatch: pytest.MonkeyPatch) -> None:
        assert fresh_convert(text) == text

        def fail(*args: object, **kwargs: object) -> str:
            raise AssertionError("parser must not run")

        convert("warm up")  # build the grammar first
        monkeypatch.setattr(ParserElement, "transform_string", fail)
        assert convert(text) is text

    @pytest.mark.parametrize("text", [t for t in CORPUS if t not in ("", "plain text only")])
    def test_markup_goes_to_parser(self, text: str) -> None:
        trigger = parser_module._get_pool(MarkupElements()).trigger
        assert trigger is not None
        assert trigger.search(text) is not None

    def test_fuzz_fast_path_is_sound(self) -> None:
        """Wherever the fast path would fire, the parser leaves the text as is."""
        plain = list("abAHQ ж1\n\t\r.,:;()'\"/=")
        # Whitespace pyparsing does not treat as White(): NBSP, em space, etc.
        odd_spaces = ["\xa0", "\u2003", "\u3000", "\f", "\v"]
        special = list("*-_#+^~?!|[]{}\\")
        snippets = ["h1. ", "H1. ", "bq. ", "{color:red}", "{COLOR:red}", "--", "??"]
        alphabet = plain + odd_spaces + special + snippets
        weights = [6] * len(plain) + [2] * len(odd_spaces) + [1] * len(special) + [1] * len(snippets)
        trigger = parser_module._get_pool(MarkupElements()).trigger
        assert trigger is not None
        rng = random.Random(20261206)
        checked = 0
        for _ in range(4000):
            text = "".join(rng.choices(alphabet, weights, k=rng.randint(1, 30)))
            if trigger.search(text) is None:
                checked += 1
                assert slow_convert(text) == text, repr(text)
        assert checked > 500

    def test_element_without_trigger_disables_fast_path(self) -> None:
        class Shout(AbstractMarkup):
            @property
            def expr(self) -> ParserElement:
                return Literal("hello").set_parse_action(lambda: "HELLO")

        elements = MarkupElements([Shout, Bold])
        assert elements.trigger_pattern() is None
        assert convert("say hello", elements=elements) == "say HELLO"

    def test_subclass_overriding_expr_must_declare_trigger(self) -> None:
        class CodeOtherGrammar(Code):
            @property
            def expr(self) -> ParserElement:
                return Literal("@@").set_parse_action(lambda: "AT")

        elements = MarkupElements()
        elements.replace(Code, CodeOtherGrammar)
        assert elements.trigger_pattern() is None
        assert convert("x @@ y", elements=elements) == "x AT y"

    def test_subclass_overriding_action_keeps_fast_path(self) -> None:
        class MentionUpper(Mention):
            def action(self, tokens: object) -> str:
                return super().action(tokens).upper()  # type: ignore[arg-type]

        elements = MarkupElements()
        elements.replace(Mention, MentionUpper)
        assert elements.trigger_pattern() is not None
        assert convert("[~ivan]", elements=elements) == "@IVAN"

    def test_custom_elements_subclass_overriding_expr(self) -> None:
        class MyElements(MarkupElements):
            def expr(
                self,
                inline_markup: Forward,
                markup: Forward,
                usernames: dict[str, str],
                elements: Iterable[type[AbstractMarkup]],
            ) -> ParseExpression:
                return super().expr(inline_markup, markup, usernames, elements)

        assert MyElements().trigger_pattern() is None


class TestTriggerRegressions:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("a -\xa0x- b", "a ~~\xa0x~~ b"),
            ("a -\u2003x- b", "a ~~\u2003x~~ b"),
            ("a ^\xa0x^ b", "a <sup>\xa0x</sup> b"),
            ("a ~\fx~ b", "a <sub>\fx</sub> b"),
            ("-\vx-", "~~\vx~~"),
        ],
    )
    def test_quoted_element_after_non_pyparsing_whitespace(self, text: str, expected: str) -> None:
        # pyparsing's White() is " \t\r\n" only; NBSP and friends start an element.
        assert fresh_convert(text) == expected
        assert convert(text) == expected

    @pytest.mark.parametrize("token", ["*", "-", "+", "^", "~", "??"])
    @pytest.mark.parametrize("space", ["\xa0", "\u2003", "\u3000", "\f", "\v", "\x1c"])
    def test_fast_path_matches_parser_for_unicode_spaces(self, token: str, space: str) -> None:
        text = f"a {token}{space}x{token} b"
        assert convert(text) == fresh_convert(text)

    def test_subclass_overriding_init_must_declare_trigger(self) -> None:
        class PlusList(UnorderedList):
            def __init__(
                self, inline_markup: Forward, markup: Forward, usernames: dict[str, str] | None = None
            ) -> None:
                List.__init__(
                    self,
                    nested_token="#",
                    nested_indent=2,
                    tokens="+",
                    indent=2,
                    bullet="-",
                    inline_markup=inline_markup,
                    markup=markup,
                    usernames=usernames,
                )

        elements = MarkupElements()
        elements.replace(UnorderedList, PlusList)
        assert resolve_trigger(PlusList) is None
        assert elements.trigger_pattern() is None
        assert convert("+ item\n++ nested", elements=elements) == "- item\n  - nested"

    def test_subclass_overriding_init_with_own_trigger_keeps_fast_path(self) -> None:
        class PlusList(UnorderedList):
            @classmethod
            def trigger(cls) -> str:
                return r"(?m:^[ \t]*\#?\++ )"

            def __init__(
                self, inline_markup: Forward, markup: Forward, usernames: dict[str, str] | None = None
            ) -> None:
                List.__init__(
                    self,
                    nested_token="#",
                    nested_indent=2,
                    tokens="+",
                    indent=2,
                    bullet="-",
                    inline_markup=inline_markup,
                    markup=markup,
                    usernames=usernames,
                )

        elements = MarkupElements()
        elements.replace(UnorderedList, PlusList)
        assert elements.trigger_pattern() is not None
        assert convert("+ item\n++ nested", elements=elements) == "- item\n  - nested"

    def test_all_default_elements_have_triggers(self) -> None:
        missing = [e.__name__ for e in MarkupElements() if resolve_trigger(e) is None]
        assert missing == []

    def test_trigger_does_not_shadow_docstring(self) -> None:
        from jira2markdown.markup.text_effects import EscSpecialChars

        assert EscSpecialChars.__doc__ is not None
        assert "Escapes" in EscSpecialChars.__doc__

    def test_cache_hit_not_blocked_by_build(self, monkeypatch: pytest.MonkeyPatch) -> None:
        convert("*warm*")  # default grammar is cached
        building = threading.Event()
        release = threading.Event()
        real_build = parser_module._build_grammar

        def slow_build(elements: MarkupElements, usernames: dict[str, str] | None = None) -> parser_module._Grammar:
            building.set()
            release.wait(5)
            return real_build(elements, usernames)

        monkeypatch.setattr(parser_module, "_build_grammar", slow_build)
        builder = threading.Thread(target=convert, args=("*a*",), kwargs={"elements": MarkupElements([Bold])})
        builder.start()
        assert building.wait(5)
        results: list[str] = []
        hit = threading.Thread(target=lambda: results.append(convert("*bold*")))
        try:
            # The default grammar is served while another key is being built.
            hit.start()
            hit.join(2)
            assert not hit.is_alive(), "cache hit waited for an unrelated build"
            assert results == ["**bold**"]
        finally:
            release.set()
            builder.join()

    def test_concurrent_lookup_keeps_one_pool(self) -> None:
        barrier = threading.Barrier(4)
        pools: list[parser_module._GrammarPool] = []

        def worker() -> None:
            barrier.wait()
            pools.append(parser_module._get_pool(MarkupElements([Bold, Mention])))

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert len({id(p) for p in pools}) == 1


class Counter:
    def __init__(self, *, tracked: bool) -> None:
        self.value = 0
        if tracked:
            track_state(self)

    def reset(self) -> None:
        self.value = 0


def footnote_element(*, tracked: bool) -> type[AbstractMarkup]:
    class Footnote(AbstractMarkup):
        def __init__(self, inline_markup: Forward, markup: Forward, usernames: dict[str, str] | None = None) -> None:
            super().__init__(inline_markup=inline_markup, markup=markup, usernames=usernames)
            self.counter = Counter(tracked=tracked)

        @classmethod
        def trigger(cls) -> str:
            return r"\(\*\)"

        def action(self, tokens: ParseResults) -> str:
            self.counter.value += 1
            return f"[^{self.counter.value}]"

        @property
        def expr(self) -> ParserElement:
            return Literal("(*)").set_parse_action(self.action)

    return Footnote


class TestTrackState:
    def test_tracked_state_is_reset_before_each_call(self) -> None:
        elements = MarkupElements([footnote_element(tracked=True)])
        results = [convert("a (*) b (*)", elements=elements) for _ in range(3)]
        assert results == ["a [^1] b [^2]"] * 3

    def test_tracked_state_reset_after_fast_path(self) -> None:
        elements = MarkupElements([footnote_element(tracked=True)])
        assert convert("a (*)", elements=elements) == "a [^1]"
        assert convert("plain", elements=elements) == "plain"  # fast path, state untouched
        assert convert("(*) (*)", elements=elements) == "[^1] [^2]"

    def test_tracked_state_reset_after_failed_call(self) -> None:
        footnote = footnote_element(tracked=True)

        class FailingFootnote(footnote):  # type: ignore[valid-type,misc]
            @classmethod
            def trigger(cls) -> str:
                return r"\(\*\)|\(!\)"

            def fail(self) -> str:
                raise RuntimeError("element failed")

            @property
            def expr(self) -> ParserElement:
                footnote_expr: ParserElement = super().expr
                return footnote_expr | Literal("(!)").set_parse_action(self.fail)

        elements = MarkupElements([FailingFootnote])
        with pytest.raises(RuntimeError, match="element failed"):
            convert("(*) (*) (!)", elements=elements)  # counter left at 2
        assert convert("(*)", elements=elements) == "[^1]"

    def test_untracked_state_carries_over(self) -> None:
        # Documented behaviour: state not registered with track_state() survives
        # between calls because the cached grammar reuses element instances.
        elements = MarkupElements([footnote_element(tracked=False)])
        assert convert("a (*) b (*)", elements=elements) == "a [^1] b [^2]"
        assert convert("a (*) b (*)", elements=elements) == "a [^3] b [^4]"

    def test_track_state_outside_build_is_ignored(self) -> None:
        counter = Counter(tracked=True)  # no grammar is being built: no error, not collected
        assert convert("* a") == "- a"
        grammar = parser_module._get_pool(MarkupElements())._idle[0]
        assert grammar.states, "list indent states must be collected"
        assert counter not in grammar.states


class ToggleBold(MarkupElements):
    """Grammar depends on an instance attribute the cache key does not see."""

    def __init__(self, *, bold: bool) -> None:
        super().__init__()
        self.bold = bold

    def expr(
        self,
        inline_markup: Forward,
        markup: Forward,
        usernames: dict[str, str],
        elements: Iterable[type[AbstractMarkup]],
    ) -> ParseExpression:
        selected = [e for e in elements if self.bold or e is not Bold]
        return super().expr(inline_markup, markup, usernames, selected)


class TestElementsSubclass:
    def test_instances_with_different_settings_get_own_grammar(self) -> None:
        assert convert("*x*", elements=ToggleBold(bold=True)) == "**x**"
        assert convert("*x*", elements=ToggleBold(bold=False)) == r"\*x\*"
        assert convert("*x*", elements=ToggleBold(bold=True)) == "**x**"

    def test_subclass_overriding_expr_is_not_cached(self) -> None:
        convert("*x*", elements=ToggleBold(bold=True))
        assert parser_module._cache == {}

    def test_subclass_without_expr_override_is_cached(self) -> None:
        class Plain(MarkupElements):
            pass

        convert("*x*", elements=Plain())
        assert len(parser_module._cache) == 1


class TestNestedConvert:
    @staticmethod
    def nested_elements(nested_text: str) -> MarkupElements:
        footnote = footnote_element(tracked=True)

        class FootnoteWithInclude(footnote):  # type: ignore[valid-type,misc]
            @classmethod
            def trigger(cls) -> str:
                return r"\(\*\)|\{include\}"

            def include(self) -> str:
                return convert(nested_text, elements=elements)

            @property
            def expr(self) -> ParserElement:
                footnote_expr: ParserElement = super().expr
                return footnote_expr | Literal("{include}").set_parse_action(self.include)

        elements = MarkupElements([FootnoteWithInclude])
        return elements

    def test_nested_call_does_not_reset_outer_state(self) -> None:
        elements = self.nested_elements("(*)")
        # 0.7.0 semantics: the nested call counts on its own, the outer goes on.
        assert convert("(*) (*) {include} (*)", elements=elements) == "[^1] [^2] [^1] [^3]"
        assert convert("(*) {include}", elements=elements) == "[^1] [^1]"

    def test_nested_fast_path(self) -> None:
        elements = self.nested_elements("plain")
        assert convert("(*) {include} (*)", elements=elements) == "[^1] plain [^2]"

    def test_grammar_returned_after_error(self) -> None:
        footnote = footnote_element(tracked=True)

        class Failing(footnote):  # type: ignore[valid-type,misc]
            @classmethod
            def trigger(cls) -> str:
                return r"\(\*\)|\(!\)"

            def fail(self) -> str:
                raise RuntimeError("element failed")

            @property
            def expr(self) -> ParserElement:
                footnote_expr: ParserElement = super().expr
                return footnote_expr | Literal("(!)").set_parse_action(self.fail)

        elements = MarkupElements([Failing])
        with pytest.raises(RuntimeError, match="element failed"):
            convert("(*) (!)", elements=elements)
        assert len(parser_module._get_pool(elements)._idle) == 1
        assert convert("(*)", elements=elements) == "[^1]"

    def test_nested_call_reuses_pooled_grammar(self, monkeypatch: pytest.MonkeyPatch) -> None:
        class Include(AbstractMarkup):
            @classmethod
            def trigger(cls) -> str:
                return r"\{include\}"

            def include(self) -> str:
                return convert("[~a] *b*", usernames={"a": "Bob"}, elements=elements)

            @property
            def expr(self) -> ParserElement:
                return Literal("{include}").set_parse_action(self.include)

        elements = MarkupElements([Include, *MarkupElements()])
        convert("warm up {include}", elements=elements)
        builds: list[MarkupElements] = []

        def no_build(elements: MarkupElements, usernames: dict[str, str] | None = None) -> parser_module._Grammar:
            builds.append(elements)
            raise AssertionError("a grammar was built")

        monkeypatch.setattr(parser_module, "_build_grammar", no_build)
        result = convert("[~a] {include} [~a]\n* a\n** b", usernames={"a": "Alice"}, elements=elements)
        assert builds == []  # outer and nested grammars come from the pool
        assert result == "@Alice @Bob **b** @Alice\n- a\n  - b"


def element_with_trigger(pattern: str) -> type[AbstractMarkup]:
    class Custom(AbstractMarkup):
        @classmethod
        def trigger(cls) -> str:
            return pattern

        @property
        def expr(self) -> ParserElement:
            return Literal("foo").set_parse_action(lambda: "FOO")

    return Custom


class TestTriggerValidation:
    def test_global_flag_gives_clear_error(self) -> None:
        elements = MarkupElements([Bold, element_with_trigger(r"(?i)foo")])
        with pytest.raises(ValueError, match=r"Custom\.trigger\(\).*\(\?i:foo\)"):
            convert("x foo", elements=elements)

    def test_invalid_regex_names_element(self) -> None:
        elements = MarkupElements([element_with_trigger(r"foo(")])
        with pytest.raises(ValueError, match=r"Custom\.trigger\(\) is not a valid regex"):
            convert("x foo", elements=elements)

    def test_scoped_flag_works(self) -> None:
        elements = MarkupElements([Bold, element_with_trigger(r"(?i:foo)")])
        assert convert("x foo", elements=elements) == "x FOO"
        assert convert("x FOO bar", elements=elements) == "x FOO bar"
        assert convert("plain", elements=elements) == "plain"
