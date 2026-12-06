from pyparsing import Keyword, LineEnd, LineStart, Optional, ParserElement, White, WordEnd, WordStart, replace_with

from jira2markdown.markup.base import AbstractMarkup


class LineBreak(AbstractMarkup):
    @classmethod
    def trigger(cls) -> str:
        return r"\\\\"

    @property
    def expr(self) -> ParserElement:
        return Keyword("\\\\", ident_chars="\\").set_parse_action(replace_with("\n"))


class Ndash(AbstractMarkup):
    @classmethod
    def trigger(cls) -> str:
        return "--"

    @property
    def expr(self) -> ParserElement:
        return WordStart() + Keyword("--", ident_chars="-").set_parse_action(replace_with("\u2013")) + WordEnd()


class Mdash(AbstractMarkup):
    @classmethod
    def trigger(cls) -> str:
        return "---"

    @property
    def expr(self) -> ParserElement:
        return WordStart() + Keyword("---", ident_chars="-").set_parse_action(replace_with("\u2014")) + WordEnd()


class Ruler(AbstractMarkup):
    @classmethod
    def trigger(cls) -> str:
        return "----"

    is_inline_element = False

    @property
    def expr(self) -> ParserElement:
        # Text with dashed below it turns into a heading. To prevent this
        # add a line break before the dashes.
        return (
            (LineStart() | LineBreak(**self.init_kwargs).expr)
            + (Optional(White()) + Keyword("----", ident_chars="-") + Optional(White())).set_parse_action(
                replace_with("\n----"),
            )
            + LineEnd()
        )
