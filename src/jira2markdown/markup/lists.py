from __future__ import annotations

import re
from typing import Any

from pyparsing import (
    Char,
    Combine,
    Forward,
    LineEnd,
    LineStart,
    OneOrMore,
    Optional,
    ParseException,
    ParserElement,
    ParseResults,
    Regex,
    SkipTo,
    StringEnd,
    Token,
)

from jira2markdown.markup.advanced import Panel
from jira2markdown.markup.base import AbstractMarkup, track_state
from jira2markdown.markup.text_effects import BlockQuote, Color


class ListIndentState:
    def __init__(self) -> None:
        self.indent = 0
        track_state(self)

    def reset(self) -> None:
        self.indent = 0


class ListIndent(Token):
    def __init__(self, indent_state: ListIndentState, tokens: str) -> None:
        super().__init__()

        self.indent_state = indent_state
        self.tokens = tokens

    # pyparsing 3.x: no public snake_case alias for parseImpl exists.
    # camelCase is the only correct override point for Token subclasses.
    def parseImpl(self, instring: str, loc: int, doActions: bool = True) -> tuple[int, Any]:  # noqa: N802
        # Plain string checks rather than pyparsing expressions built here: an
        # expression created while parsing would take the process-wide default
        # whitespace and skip spaces before the bullets (#34).
        for token in self.tokens:
            for indent in range(self.indent_state.indent + 1, max(0, self.indent_state.indent - 2), -1):
                bullets = token * indent + " "
                if instring.startswith(bullets, loc):
                    self.indent_state.indent = indent
                    return loc + len(bullets), bullets

        raise ParseException(instring, loc, f"Expected list bullets {self.tokens!r}", self)


class List(AbstractMarkup):
    is_inline_element = False

    def __init__(
        self,
        nested_token: str,
        nested_indent: int,
        tokens: str,
        indent: int,
        bullet: str,
        inline_markup: Forward,
        markup: Forward,
        usernames: dict[str, str] | None = None,
    ) -> None:
        super().__init__(inline_markup=inline_markup, markup=markup, usernames=usernames)

        self.nested_token = nested_token
        self.nested_indent = nested_indent
        self.tokens = tokens
        self.indent = indent
        self.bullet = bullet

        self.indent_state = ListIndentState()

    def action(self, tokens: ParseResults) -> str:
        result = []

        for line in tokens:
            bullets, text = line.split(" ", maxsplit=1)

            nested_indent = 0
            while bullets[0] == self.nested_token:
                nested_indent += 1
                bullets = bullets[1:]

            count = nested_indent * self.nested_indent + len(bullets) * self.indent

            line_padding = " " * count
            item_padding = " " * (count - self.indent) + self.bullet + " "
            text = self.markup.transform_string(text).splitlines() or [""]

            result.append(
                "\n".join([item_padding + line if i == 0 else line_padding + line for i, line in enumerate(text)]),
            )

        self.indent_state.reset()
        text_end = "\n" if (tokens[-1][-1] == "\n") else ""
        return "\n".join(result) + text_end

    @property
    def expr(self) -> ParserElement:
        WHITESPACE = Regex(r"[ \t]+", flags=re.UNICODE)
        EOL = LineEnd()
        LIST_BREAK = EOL + Optional(WHITESPACE) + EOL | StringEnd()
        IGNORE = BlockQuote(**self.init_kwargs).expr | Panel(**self.init_kwargs).expr | Color(**self.init_kwargs).expr
        ROW = (
            LineStart()
            + Optional(WHITESPACE).suppress()
            + Combine(
                Optional(self.nested_token, default="")
                + ListIndent(self.indent_state, self.tokens)
                + SkipTo(
                    EOL + Optional(WHITESPACE) + Char(self.nested_token + self.tokens) | LIST_BREAK,
                    ignore=IGNORE,
                )
                + Optional(EOL),
            )
        )

        return OneOrMore(ROW, stop_on=LIST_BREAK).set_parse_action(self.action)


class UnorderedList(List):
    @classmethod
    def trigger(cls) -> str:
        # Optional nested "#", then "*" / "-" bullets and a space at line start.
        return r"(?m:^[ \t]*\#?[*-]+ )"

    def __init__(
        self,
        inline_markup: Forward,
        markup: Forward,
        usernames: dict[str, str] | None = None,
    ) -> None:
        super().__init__(
            nested_token="#",
            nested_indent=3,
            tokens="*-",
            indent=2,
            bullet="-",
            inline_markup=inline_markup,
            markup=markup,
            usernames=usernames,
        )

    def action(self, tokens: ParseResults) -> str:
        result = super().action(tokens)
        first_line = (result.splitlines() or [""])[0].strip()

        # Text with dashed below it turns into a heading. To prevent this
        # add a line break before an empty list.
        if first_line == "-":
            return "\n" + result
        else:
            return result


class OrderedList(List):
    @classmethod
    def trigger(cls) -> str:
        # Optional nested "*", then "#" bullets and a space at line start.
        return r"(?m:^[ \t]*\*?\#+ )"

    def __init__(
        self,
        inline_markup: Forward,
        markup: Forward,
        usernames: dict[str, str] | None = None,
    ) -> None:
        super().__init__(
            nested_token="*",
            nested_indent=2,
            tokens="#",
            indent=3,
            bullet="1.",
            inline_markup=inline_markup,
            markup=markup,
            usernames=usernames,
        )
