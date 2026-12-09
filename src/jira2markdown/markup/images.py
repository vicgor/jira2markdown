import re

from pyparsing import (
    Combine,
    Literal,
    Optional,
    ParserElement,
    ParseResults,
    PrecededBy,
    Regex,
    StringStart,
    Word,
    ZeroOrMore,
    alphanums,
    printables,
)

from jira2markdown.markup.base import AbstractMarkup, link_destination


class Image(AbstractMarkup):
    ALLOWED_ATTRS = ("width", "height")

    @classmethod
    def trigger(cls) -> str:
        # Opening "!" at a word boundary and a closing "!" on the same line.
        return r"(?<!\w)![^\n]*!"

    def _parse_attrs(self, attrs: list[list[str]]) -> dict[str, str]:
        return {name_value[0].lower().strip(): name_value[-1].strip() for name_value in attrs}

    def action(self, tokens: ParseResults) -> str:
        attrs_str = " ".join(
            f"{name}={value}"
            for name, value in self._parse_attrs(tokens.attrs or []).items()
            if name in self.ALLOWED_ATTRS
        )
        if attrs_str:
            attrs_str = f"{{{attrs_str}}}"
        return f"![{tokens.url}]({link_destination(tokens.url)}){attrs_str}"

    @property
    def expr(self) -> ParserElement:
        image_attribute = (
            Word(alphanums + " ")
            + Optional(Literal("=").suppress() + Word(printables + " ", exclude_chars=",!"))
            + Optional(",").suppress()
        )
        return (StringStart() | PrecededBy(Regex(r"\W", flags=re.UNICODE), retreat=1)) + Combine(
            "!"
            # Any characters but "|", "!" and line breaks or tabs: names of
            # screenshots are often non-ASCII ("Снимок экрана 2026-12-02.png").
            # No whitespace at either end, so "Ура! и ещё!" and GitLab
            # references ("zaimix !126 — url; моно !202") stay text.
            + Regex(r"[^|!\s][^|!\r\n\t]+[^|!\s]").set_results_name("url")
            + Optional("|" + ZeroOrMore(image_attribute.set_results_name("attrs", list_all_matches=True), stop_on="!"))
            + "!",
        ).set_parse_action(self.action)
