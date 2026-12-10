import re
from string import punctuation

from pyparsing import (
    CaselessLiteral,
    Char,
    Combine,
    FollowedBy,
    Optional,
    ParserElement,
    ParseResults,
    Regex,
    SkipTo,
    StringEnd,
    Suppress,
    White,
    Word,
    alphanums,
)

from jira2markdown.markup.base import AbstractMarkup, link_destination, preceded_by_one_of


class MailTo(AbstractMarkup):
    @classmethod
    def trigger(cls) -> str:
        return r"\["

    def action(self, tokens: ParseResults) -> str:
        alias = self.markup.transform_string(getattr(tokens, "alias", ""))
        email = tokens.email

        if (alias == email) or (len(alias.strip()) == 0):
            return f"<{email}>"
        else:
            return f"[{alias}](mailto:{tokens.email})"

    @property
    def expr(self) -> ParserElement:
        return Combine(
            "["
            + Optional(SkipTo("|", fail_on="]").set_results_name("alias") + "|")
            + "mailto:"
            + Word(alphanums + "@.-_+").set_results_name("email")
            + "]",
        ).set_parse_action(self.action)


class Link(AbstractMarkup):
    URL_PREFIXES = ["http", "ftp"]

    @classmethod
    def trigger(cls) -> str:
        return r"\["

    def action(self, tokens: ParseResults) -> str:
        alias = self.markup.transform_string(getattr(tokens, "alias", ""))
        url = tokens.url

        # "[ ABC-1 | https://... ]" (Jira Service Desk notifications) is a link too.
        stripped = url.strip()
        if stripped.lower().startswith(("www.", *self.URL_PREFIXES)):
            url = stripped
            alias = alias.strip()

        if url.lower().startswith("www."):
            url = f"https://{url}"

        if not any(map(url.lower().startswith, self.URL_PREFIXES)):
            url = self.markup.transform_string(url)
            return rf"[{alias}\|{url}]" if alias else f"[{url}]"

        return f"[{alias}]({url})" if len(alias) > 0 else f"<{url}>"

    @property
    def expr(self) -> ParserElement:
        return Combine(
            "["
            + Optional(SkipTo("|", fail_on="]").set_results_name("alias") + "|")
            + SkipTo("]").set_results_name("url")
            + "]",
        ).set_parse_action(self.action)


class Url(AbstractMarkup):
    """Keeps a bare URL as is, so text effects don't apply inside it (e.g. ``/-path-``).

    The match also takes trailing punctuation such as ``.``, ``)`` or ``>``
    (``(http://x/a)`` matches ``http://x/a)``). That is harmless while the URL
    is returned unchanged; an override that wraps the URL (e.g. in ``<...>``)
    has to strip such characters itself.
    """

    @classmethod
    def trigger(cls) -> str:
        return r"(?i:https?|ftp)://"

    @property
    def expr(self) -> ParserElement:
        # Stops at whitespace and at characters that are not valid in a URL but
        # start Jira markup: "|" (tables), "[" "]" (links), "{" "}" (macros) and
        # a backslash (the "\\" line break).
        return Regex(r"(?:https?|ftp)://[^\s|\[\]{}\\]+", flags=re.IGNORECASE)


class Attachment(AbstractMarkup):
    @classmethod
    def trigger(cls) -> str:
        return r"\[\^"

    def action(self, tokens: ParseResults) -> str:
        return f"[{tokens.filename}]({link_destination(tokens.filename)})"

    @property
    def expr(self) -> ParserElement:
        return Combine("[^" + SkipTo("]").set_results_name("filename") + "]").set_parse_action(self.action)


class Mention(AbstractMarkup):
    @classmethod
    def trigger(cls) -> str:
        return r"\["

    def action(self, tokens: ParseResults) -> str:
        username = self.usernames.get(tokens.accountid)
        return f"@{tokens.accountid}" if username is None else f"@{username}"

    @property
    def expr(self) -> ParserElement:
        MENTION = Combine(
            "["
            + Optional(
                SkipTo("|", fail_on="]") + Suppress("|"),
                default="",
            )
            + "~"
            + Optional(CaselessLiteral("accountid:"))
            # Cloud account ids ("557058:f0e1...") and Server logins with dots,
            # underscores, "@" or non-ASCII letters: no whitespace, "|", "[" or "]".
            + Regex(r"[^\s|\[\]]+").set_results_name("accountid")
            + "]",
        )
        # At the start, or after whitespace or punctuation other than "]";
        # otherwise a space is inserted before the mention.
        PRECEDED_BY_SEP = preceded_by_one_of(" \t\r\n" + punctuation.replace("]", ""))
        return (
            Optional(PRECEDED_BY_SEP, default=" ")
            + MENTION.set_parse_action(self.action)
            + (
                StringEnd()
                | Optional(FollowedBy(White() | Char(punctuation, exclude_chars="[") | MENTION), default=" ")
            )
        )
