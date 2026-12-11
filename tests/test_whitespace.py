"""jira2markdown must not change pyparsing's process-wide default whitespace (#34)."""

from __future__ import annotations

import subprocess
import sys
import threading
from collections import Counter
from typing import TYPE_CHECKING

import pytest
from pyparsing import ParseExpression, ParserElement, Word, alphas

from jira2markdown import MarkupElements, convert
from jira2markdown import parser as parser_module
from jira2markdown.markup.text_effects import Bold

if TYPE_CHECKING:
    from collections.abc import Iterator

TEXTS = [
    "h2. Title\n* a *bold*\n** b -strike-\n*** c\n# one\n## two\n#* mixed",
    "{panel:title=T}x{panel} {quote}q{quote} bq. quote\n{code:sql}SELECT 1{code} {noformat}n{noformat}",
    "||h1||h2||\n|[link|http://x]|[~user]|\n|!img.png|thumbnail!|[^file name.txt]|",
    "{color:red}red{color} +u+ ??c?? ^s^ ~s~ {{mono}} {{{}x{}}} {*}b{*} _e_ \\\\ ---- -- ---",
]


@pytest.fixture(autouse=True)
def _clean_cache() -> Iterator[None]:
    parser_module.clear_cache()
    yield
    parser_module.clear_cache()


def test_import_and_convert_keep_default_whitespace() -> None:
    # A fresh interpreter: in this one jira2markdown is imported already.
    code = (
        "from pyparsing import ParserElement, Word, alphas\n"
        "default = ParserElement.DEFAULT_WHITE_CHARS\n"
        "before = Word(alphas) + Word(alphas)\n"
        "import jira2markdown\n"
        "assert ParserElement.DEFAULT_WHITE_CHARS == default, 'changed by import'\n"
        "assert jira2markdown.convert('* a *b*') == '- a **b**'\n"
        "assert ParserElement.DEFAULT_WHITE_CHARS == default, 'changed by convert'\n"
        "after = Word(alphas) + Word(alphas)\n"
        "assert before.parse_string('hello world').as_list() == ['hello', 'world']\n"
        "assert after.parse_string('hello world').as_list() == ['hello', 'world']\n"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr


def test_other_grammar_still_skips_whitespace() -> None:
    before = Word(alphas) + Word(alphas)
    convert(TEXTS[0])
    after = Word(alphas) + Word(alphas)
    assert before.parse_string("hello world").as_list() == ["hello", "world"]
    assert after.parse_string("hello world").as_list() == ["hello", "world"]


def test_custom_default_is_restored() -> None:
    saved = ParserElement.DEFAULT_WHITE_CHARS
    ParserElement.set_default_whitespace_chars(" ")
    try:
        assert convert("* a\n** *b*") == "- a\n  - **b**"
        assert ParserElement.DEFAULT_WHITE_CHARS == " "
    finally:
        ParserElement.set_default_whitespace_chars(saved)


def test_grammar_does_not_skip_whitespace_whatever_the_default() -> None:
    expected = [convert(text) for text in TEXTS]
    parser_module.clear_cache()
    saved = ParserElement.DEFAULT_WHITE_CHARS
    ParserElement.set_default_whitespace_chars(" \t")
    try:
        assert [convert(text) for text in TEXTS] == expected
    finally:
        ParserElement.set_default_whitespace_chars(saved)


def test_default_restored_after_failed_build() -> None:
    class Broken(MarkupElements):
        def expr(self, *args: object, **kwargs: object) -> ParseExpression:
            raise RuntimeError("broken grammar")

    default = ParserElement.DEFAULT_WHITE_CHARS
    with pytest.raises(RuntimeError, match="broken grammar"):
        convert("*x*", elements=Broken())
    assert ParserElement.DEFAULT_WHITE_CHARS == default


def test_concurrent_builds_restore_default() -> None:
    default = ParserElement.DEFAULT_WHITE_CHARS
    barrier = threading.Barrier(4)
    results: list[str] = []

    def worker(i: int) -> None:
        elements = MarkupElements([Bold] * (i + 1))  # a new cache key per thread
        barrier.wait()
        results.append(convert("*x* y", elements=elements))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == ["**x** y"] * 4
    assert ParserElement.DEFAULT_WHITE_CHARS == default


def test_no_expressions_created_while_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    # An expression created while parsing would take the process-wide default
    # whitespace, which is no longer empty. pyparsing's scan_string creates an
    # Empty() per call, but sets its whitespace from the grammar explicitly.
    for text in TEXTS:
        convert(text, elements=MarkupElements())  # build and warm up the grammar
    created: Counter[str] = Counter()
    original_init = ParserElement.__init__

    def spy(self: ParserElement, *args: object, **kwargs: object) -> None:
        created[type(self).__name__] += 1
        original_init(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(ParserElement, "__init__", spy)
    for text in TEXTS:
        convert(text)
    assert set(created) <= {"Empty"}
