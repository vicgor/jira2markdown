import re

from pyparsing import (
    CaselessLiteral,
    Char,
    Combine,
    LineEnd,
    LineStart,
    Literal,
    OneOrMore,
    Optional,
    ParserElement,
    ParseResults,
    QuotedString,
    Regex,
    SkipTo,
    StringEnd,
    Suppress,
    White,
    Word,
    alphas,
    hexnums,
    nums,
    replace_with,
)

from jira2markdown.markup.base import AbstractMarkup, not_followed_by_word, not_preceded_by_word
from jira2markdown.markup.images import Image
from jira2markdown.markup.links import Attachment, Link, Mention


class QuotedElement(AbstractMarkup):
    TOKEN = ""
    QUOTE_CHAR = ""
    END_QUOTE_CHAR = ""

    #: Quotes for the brace form ``{T}text{T}`` (see :class:`BraceEffect`);
    #: ``QUOTE_CHAR`` / ``END_QUOTE_CHAR`` if empty. The brace form may sit
    #: inside a word, where ``_`` does not emphasize in CommonMark.
    BRACE_QUOTE_CHAR = ""
    BRACE_END_QUOTE_CHAR = ""

    def action(self, tokens: ParseResults) -> str:
        return (
            self.QUOTE_CHAR + self.inline_markup.transform_string(tokens[0]) + (self.END_QUOTE_CHAR or self.QUOTE_CHAR)
        )

    @classmethod
    def brace_quotes(cls) -> tuple[str, str]:
        start = cls.BRACE_QUOTE_CHAR or cls.QUOTE_CHAR
        end = cls.BRACE_END_QUOTE_CHAR or cls.BRACE_QUOTE_CHAR or cls.END_QUOTE_CHAR or cls.QUOTE_CHAR
        return start, end

    @classmethod
    def trigger(cls) -> str:
        # Opening TOKEN after a non-word char (or at the start), followed by a
        # char that is neither pyparsing whitespace (" \t\r\n", as checked by
        # ``~White()``) nor a TOKEN char, and a later TOKEN. Not ``\s``: it
        # also covers NBSP, \f, \v etc., which the grammar accepts.
        # The later TOKEN may sit on another line only via an ignored element
        # ({color}, links, mentions, images, attachments), whose own triggers
        # cover that case.
        token = re.escape(cls.TOKEN)
        token_chars = re.escape("".join(sorted(set(cls.TOKEN))))
        return rf"(?<!\w){token}[^ \t\r\n{token_chars}](?s:.*){token}"

    def get_ignore_expr(self) -> ParserElement:
        return Color(**self.init_kwargs).expr

    @property
    def expr(self) -> ParserElement:
        TOKEN = Suppress(self.TOKEN)
        IGNORE = White() + TOKEN | self.get_ignore_expr()
        ELEMENT = Combine(
            TOKEN
            # "}" right after or "{" right before a token belongs to the brace
            # form; a mixed pair such as "{*}x*" is not an effect.
            # One NotAny instead of "~White() & ~Char(...)": Each is slow.
            + ~(White() | Char(self.TOKEN + "}"))
            + SkipTo(TOKEN, ignore=IGNORE, fail_on="\n").add_condition(lambda t: not t[0].endswith("{"))
            + TOKEN
            + not_followed_by_word(),
        )

        return not_preceded_by_word() + Combine(
            ELEMENT.set_parse_action(self.action) + Optional(~ELEMENT, default=" "),
        )


class Bold(QuotedElement):
    TOKEN = "*"
    QUOTE_CHAR = "**"


class Strikethrough(QuotedElement):
    TOKEN = "-"
    QUOTE_CHAR = "~~"

    @classmethod
    def trigger(cls) -> str:
        # Every extra ignored element starts with "{", "[" or "!", which the
        # triggers of those elements already cover.
        return super().trigger()

    def get_ignore_expr(self) -> ParserElement:
        return (
            Color(**self.init_kwargs).expr
            | Attachment(**self.init_kwargs).expr
            | Mention(**self.init_kwargs).expr
            | Link(**self.init_kwargs).expr
            | Image(**self.init_kwargs).expr
        )


class Underline(QuotedElement):
    TOKEN = "+"
    QUOTE_CHAR = "<u>"
    END_QUOTE_CHAR = "</u>"


class Emphasis(QuotedElement):
    TOKEN = "_"
    QUOTE_CHAR = "_"
    # "_" does not emphasize inside a word in CommonMark, "*" does.
    BRACE_QUOTE_CHAR = "*"


class InlineQuote(QuotedElement):
    TOKEN = "??"
    QUOTE_CHAR = "<q>"
    END_QUOTE_CHAR = "</q>"


class Superscript(QuotedElement):
    TOKEN = "^"
    QUOTE_CHAR = "<sup>"
    END_QUOTE_CHAR = "</sup>"

    @classmethod
    def trigger(cls) -> str:
        # Every extra ignored element starts with "{", "[" or "!", which the
        # triggers of those elements already cover.
        return super().trigger()

    def get_ignore_expr(self) -> ParserElement:
        return Color(**self.init_kwargs).expr | Attachment(**self.init_kwargs).expr


class Subscript(QuotedElement):
    TOKEN = "~"
    QUOTE_CHAR = "<sub>"
    END_QUOTE_CHAR = "</sub>"

    @classmethod
    def trigger(cls) -> str:
        # Every extra ignored element starts with "{", "[" or "!", which the
        # triggers of those elements already cover.
        return super().trigger()

    def get_ignore_expr(self) -> ParserElement:
        return Color(**self.init_kwargs).expr | Mention(**self.init_kwargs).expr


class BraceEffect(AbstractMarkup):
    """Text effects in Jira's brace form: ``{*}bold{*}``, ``{-}deleted{-}`` etc.

    The Jira editor writes this form when an effect touches other characters
    (``foo{*}bar{*}baz``), so it has no word-boundary checks. Both tokens must
    be in the brace form, the text stays on one line and runs to the nearest
    closing token. The Markdown quotes come from the effect classes in
    :attr:`EFFECTS`.

    One element with one regex for all tokens, not an alternative in each
    effect: it is tried at every position, and seven nested alternatives made
    the whole conversion ~40 % slower.
    """

    EFFECTS: tuple[type[QuotedElement], ...] = (
        Bold,
        Strikethrough,
        Underline,
        Emphasis,
        InlineQuote,
        Superscript,
        Subscript,
    )

    @classmethod
    def _tokens_pattern(cls) -> str:
        # Longest first, so "??" is not read as something shorter.
        tokens = sorted((e.TOKEN for e in cls.EFFECTS), key=len, reverse=True)
        return "|".join(re.escape(t) for t in tokens)

    @classmethod
    def trigger(cls) -> str:
        return rf"\{{(?:{cls._tokens_pattern()})\}}"

    def action(self, tokens: ParseResults) -> str:
        text: str = tokens.text
        inner = text.strip()
        if not inner:
            # "{+}{+}": an empty effect the Jira editor leaves behind.
            return text
        effect = next(e for e in self.EFFECTS if e.TOKEN == tokens.token)
        start, end = effect.brace_quotes()
        # Markdown quotes must touch the text: "{*} a {*}" -> " **a** ".
        lead = text[: len(text) - len(text.lstrip())]
        trail = text[len(text.rstrip()) :]
        return lead + start + self.inline_markup.transform_string(inner) + end + trail

    @property
    def expr(self) -> ParserElement:
        pattern = rf"\{{(?P<token>{self._tokens_pattern()})\}}(?P<text>[^\n]*?)\{{(?P=token)\}}"
        return Regex(pattern).set_parse_action(self.action)


class Color(AbstractMarkup):
    @classmethod
    def trigger(cls) -> str:
        return r"\{color:"

    def action(self, tokens: ParseResults) -> str:
        text = self.inline_markup.transform_string(tokens.text)

        if tokens.red and tokens.green and tokens.blue:
            color = f"#{int(tokens.red):02x}{int(tokens.green):02x}{int(tokens.blue):02x}"
        else:
            color = tokens.color[0]

        if len(text.strip()) > 0:
            return f'<font color="{color}">{text}</font>'
        else:
            return text

    @property
    def expr(self) -> ParserElement:
        INTENSITY = Word(nums)
        ALPHA = Word(nums + ".")
        SEP = "," + Optional(White())
        RGBA = (
            CaselessLiteral("rgba(")
            + INTENSITY.set_results_name("red")
            + SEP
            + INTENSITY.set_results_name("green")
            + SEP
            + INTENSITY.set_results_name("blue")
            + SEP
            + ALPHA
            + ")"
        )

        COLOR = Word("#", hexnums) ^ Word(alphas) ^ RGBA
        expr = Combine(
            "{color:" + COLOR.set_results_name("color") + "}" + SkipTo("{color}").set_results_name("text") + "{color}",
        )

        return expr.set_parse_action(self.action)


class Quote(AbstractMarkup):
    is_inline_element = False

    @classmethod
    def trigger(cls) -> str:
        return r"bq\. "

    def action(self, tokens: ParseResults) -> str:
        return self.inline_markup.transform_string(tokens.text)

    @property
    def expr(self) -> ParserElement:
        NL = LineEnd()
        EMPTY_LINE = LineStart() + Optional(Regex(r"[ \t]+", flags=re.UNICODE)) + NL
        ROW = (
            LineStart()
            + Optional(White())
            + Literal("bq. ").set_parse_action(replace_with("> "))
            + SkipTo(NL | StringEnd()).set_results_name("text").set_parse_action(self.action)
            + NL
        )
        return OneOrMore(ROW) + (StringEnd() | Optional(EMPTY_LINE, default="\n"))


class BlockQuote(AbstractMarkup):
    @classmethod
    def trigger(cls) -> str:
        return r"\{quote\}"

    def action(self, tokens: ParseResults) -> str:
        text = self.markup.transform_string("\n".join([line.lstrip() for line in tokens[0].strip().splitlines()]))
        return "\n".join([f"> {line}" for line in text.splitlines()])

    @property
    def expr(self) -> ParserElement:
        return QuotedString("{quote}", multiline=True).set_parse_action(self.action)


class Monospaced(AbstractMarkup):
    @classmethod
    def trigger(cls) -> str:
        return r"\{\{"

    def action(self, tokens: ParseResults) -> str:
        return f"`{tokens.separated or tokens.text}`"

    @property
    def expr(self) -> ParserElement:
        # The Jira editor separates "{{" and "}}" from the text with empty "{}"
        # tokens: {{{}code{}}} is `code`. They are dropped only as a pair, so a
        # literal "{}" in code stays ({{{}.format(x)}}, {{x = {}}}). Otherwise
        # the text runs to the first "}}", as with QuotedString before.
        return Regex(
            r"\{\{(?:\{\}(?P<separated>[^\n]+?)\{\}|(?P<text>[^\n]+?))\}\}",
        ).set_parse_action(self.action)


class EscSpecialChars(AbstractMarkup):
    """
    Escapes '*' characters that are not a part of any expression grammar
    """

    @classmethod
    def trigger(cls) -> str:
        return r"\*"

    @property
    def expr(self) -> ParserElement:
        return Literal("*").set_parse_action(replace_with(r"\*"))
