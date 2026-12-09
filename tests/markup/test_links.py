import pytest

from jira2markdown.parser import convert

_USERNAMES: dict[str, str] = {"100:internal-id": "elliot"}


class TestMailTo:
    def test_basic_conversion(self) -> None:
        assert convert("[mailto:box@example.com]") == "<box@example.com>"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("[box@example.com|mailto:box@example.com]", "<box@example.com>"),
            ("[Some text|mailto:home_box@domain-name.com]", "[Some text](mailto:home_box@domain-name.com)"),
        ],
    )
    def test_alias(self, src: str, expected: str) -> None:
        assert convert(src) == expected


class TestLink:
    @pytest.mark.parametrize(
        "src,expected",
        [
            ("[http://example.com]", "<http://example.com>"),
            ("[ftp://example.com]", "<ftp://example.com>"),
            ("[WWW.EXAMPLE.COM]", "<https://WWW.EXAMPLE.COM>"),
        ],
    )
    def test_basic_conversion(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_alias(self) -> None:
        assert convert("[Example text|http://example.com]") == "[Example text](http://example.com)"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("[Text in square brackets]", "[Text in square brackets]"),
            ("[Some text|]", r"[Some text\|]"),
            ("[Some text|More text]", r"[Some text\|More text]"),
        ],
    )
    def test_text(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            # Jira Service Desk notifications put spaces around the pipe.
            ("[ ABC-1 | https://jira/browse/ABC-1]", "[ABC-1](https://jira/browse/ABC-1)"),
            ("[text| http://x ]", "[text](http://x)"),
            ("[ http://x ]", "<http://x>"),
            ("[ www.x.com]", "<https://www.x.com>"),
            ("[ *b* | http://x]", "[**b**](http://x)"),
            ("[a | b]", r"[a \| b]"),
        ],
    )
    def test_spaces_around_url(self, src: str, expected: str) -> None:
        assert convert(src) == expected


class TestAttachment:
    def test_basic_conversion(self) -> None:
        assert convert("[^attachment.ext]") == "[attachment.ext](attachment.ext)"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("[^a b (2).xlsx]", "[a b (2).xlsx](<a b (2).xlsx>)"),
            ("[^report(1).pdf]", "[report(1).pdf](<report(1).pdf>)"),
            ("[^Документ.docx]", "[Документ.docx](Документ.docx)"),
            ("[^a<b>.txt]", r"[a<b>.txt](<a\<b\>.txt>)"),
        ],
    )
    def test_name_that_needs_angle_brackets(self, src: str, expected: str) -> None:
        # A plain Markdown link target ends at a space and needs balanced parentheses.
        assert convert(src) == expected


class TestMention:
    USERNAMES = {
        "100:internal-id": "elliot",
    }

    def test_basic_conversion(self) -> None:
        assert convert("[~100:internal-id]") == "@100:internal-id"
        assert convert("[~100:internal-id]", self.USERNAMES) == "@elliot"

    def test_prefix(self) -> None:
        assert convert("[~accountId:100:internal-id]") == "@100:internal-id"
        assert convert("[~accountid:100:internal-id]", self.USERNAMES) == "@elliot"

    def test_alias(self) -> None:
        assert convert("[Firstname Lastname|~accountid:100:internal-id]") == "@100:internal-id"
        assert convert("[Firstname Lastname|~accountid:100:internal-id]", self.USERNAMES) == "@elliot"

    def test_spacing(self) -> None:
        assert convert("text[~userA]") == "text @userA"
        assert convert("[~userA]text") == "@userA text"
        assert convert("[~userA][~userB]") == "@userA @userB"
        assert convert("[~userA] [~userB]") == "@userA @userB"
        assert convert("[~userA]\t[~userB]") == "@userA\t@userB"
        assert convert("[~userA]\n[~userB]") == "@userA\n@userB"

    def test_punctuation(self) -> None:
        assert convert("[~userA].") == "@userA."
        assert convert("[~userA]:") == "@userA:"
        assert convert("[~userA]?") == "@userA?"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("([~userA])", "(@userA)"),
            (",[~userA],", ",@userA,"),
            (";[~userA]", ";@userA"),
        ],
    )
    def test_preceding_punctuation(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("[~ivan.petrov], добрый день!", "@ivan.petrov, добрый день!"),
            ("[~ivan.petrov] , добрый день!", "@ivan.petrov , добрый день!"),
            ("[~ivan_petrov] hi", "@ivan_petrov hi"),
            ("[~ivan.petrov@example.com]", "@ivan.petrov@example.com"),
            ("[~o'brien+jira]", "@o'brien+jira"),
            ("[~иванов]", "@иванов"),
            ("see [~a.b].", "see @a.b."),
            ("[Ivan Petrov|~ivan.petrov]", "@ivan.petrov"),
        ],
    )
    def test_login_characters(self, src: str, expected: str) -> None:
        # Jira Server logins often contain dots, underscores or an e-mail address.
        assert convert(src) == expected

    def test_login_with_dot_and_usernames(self) -> None:
        assert convert("[~ivan.petrov]", {"ivan.petrov": "Ivan Petrov"}) == "@Ivan Petrov"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("*[~a.b]*", "**@a.b**"),
            ("|[~a.b]|x|", "|@a.b|x|\n|---|---|\n"),
            ("-[~a.b] text-", "~~@a.b text~~"),
            ("* item [~a.b]", "- item @a.b"),
        ],
    )
    def test_login_with_dot_inside_markup(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize("src", ["[~]", "[~ a]", "[~a b]", "[~a[b]"])
    def test_not_a_mention(self, src: str) -> None:
        assert convert(src) == src

    def test_pipe_in_login_is_not_a_mention(self) -> None:
        # Not a mention; the pipe is escaped like in any other bracketed text.
        assert convert("[~a|b]") == r"[~a\|b]"


class TestUrl:
    @pytest.mark.parametrize(
        "src",
        [
            "See http://example.com/-path- now",
            "see https://x/y?q=*a*&b=+c+",
            "see https://x/a^b^c and ftp://x/??a??",
            "HTTPS://EXAMPLE.COM/-A-",
            "go to https://jira/browse/ABC-1.",
            "see http://x/a*b",
            "<http://x/-a->",
        ],
    )
    def test_bare_url_is_unchanged(self, src: str) -> None:
        assert convert(src) == src

    def test_scheme_inside_a_word(self) -> None:
        # No left boundary on purpose: "http://..." glued to a word is still a URL,
        # so text effects stay out of it.
        assert convert("nothttp://x/-a-") == "nothttp://x/-a-"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("(http://x/-a-) and *bold*", "(http://x/-a-) and **bold**"),
            ("*see http://x/-a-*", "**see http://x/-a-**"),
            ("|http://x/-a-|b|", "|http://x/-a-|b|\n|---|---|\n"),
            ("* item http://x/-a-", "- item http://x/-a-"),
            ("{{http://x/-a-}}", "`http://x/-a-`"),
            ("see {{http://x/-a-}} and http://y/-b-", "see `http://x/-a-` and http://y/-b-"),
            ("{color:red}http://x/-a-{color}", '<font color="red">http://x/-a-</font>'),
            ("[x|http://x/-a-] and http://y/-b-", "[x](http://x/-a-) and http://y/-b-"),
            ("!http://x/a.png!", "![http://x/a.png](http://x/a.png)"),
            ("http://x/-a- [~ivan.petrov]", "http://x/-a- @ivan.petrov"),
        ],
    )
    def test_markup_around_url(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_line_break_after_url(self) -> None:
        # Jira's "\\" line break right after a URL is still converted.
        assert convert(r"see http://x/a\\ next") == "see http://x/a\n next"

    def test_not_a_url(self) -> None:
        assert convert("see http:/x/-a- now") == "see http:/x/~~a~~ now"
