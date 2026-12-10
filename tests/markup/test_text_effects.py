import pytest

from jira2markdown import MarkupElements
from jira2markdown.markup.text_effects import Bold, BraceEffect
from jira2markdown.parser import convert


class TestBold:
    def test_basic_conversion(self) -> None:
        assert convert("inside *some long* text") == "inside **some long** text"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("*start string end*", "**start string end**"),
            ("\n*start line end*\n", "\n**start line end**\n"),
        ],
    )
    def test_line_endings(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("start * spacing*", r"start \* spacing\*"),
            ("pre*bold*", r"pre\*bold\*"),
            ("Я*bold*", r"Я\*bold\*"),
            ("!*bold*", "!**bold**"),
        ],
    )
    def test_match_start_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("*bold *", r"\*bold \*"),
            ("*word*connector", r"\*word\*connector"),
            ("*skip *spacing * chars*", r"**skip \*spacing \* chars**"),
        ],
    )
    def test_match_end_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_multiline(self) -> None:
        assert convert("*multiline\nbold*") == "\\*multiline\nbold\\*"

    def test_single_token(self) -> None:
        assert convert("single *char") == r"single \*char"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("*some**text*", "**some** **text**"),
            ("*some*   *text*", "**some**   **text**"),
            ("**text**", r"\***text**\*"),
            ("**some****text**", r"\***some**\*\***text**\*"),
        ],
    )
    def test_adjacent_tokens(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("**", r"\*\*"),
            ("***", r"\*\*\*"),
        ],
    )
    def test_empty_text(self, src: str, expected: str) -> None:
        assert convert(src) == expected


class TestStrikethrough:
    def test_basic_conversion(self) -> None:
        assert convert("inside -some long- text") == "inside ~~some long~~ text"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("-start string end-", "~~start string end~~"),
            ("\n-start line end-\n", "\n~~start line end~~\n"),
        ],
    )
    def test_line_endings(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("no - space after start-", "no - space after start-"),
            ("word-connector- markup", "word-connector- markup"),
        ],
    )
    def test_match_start_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("-text -", "-text -"),
            ("-word-connector", "-word-connector"),
            ("-skip -spacing - chars-", "~~skip -spacing - chars~~"),
        ],
    )
    def test_match_end_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_multiline(self) -> None:
        assert convert("-multiline\nstrikethrough-") == "-multiline\nstrikethrough-"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("-some--text-", "~~some~~ ~~text~~"),
            ("-some-   -text-", "~~some~~   ~~text~~"),
            ("--text--", "-~~text~~-"),
            ("--some----text--", "-~~some~~--~~text~~-"),
        ],
    )
    def test_adjacent_tokens(self, src: str, expected: str) -> None:
        assert convert(src) == expected


class TestUnderline:
    def test_basic_conversion(self) -> None:
        assert convert("inside +some long+ text") == "inside <u>some long</u> text"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("+start string end+", "<u>start string end</u>"),
            ("\n+start line end+\n", "\n<u>start line end</u>\n"),
        ],
    )
    def test_line_endings(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("no + space after start+", "no + space after start+"),
            ("word+connector+ markup", "word+connector+ markup"),
        ],
    )
    def test_match_start_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("+text +", "+text +"),
            ("+word+connector", "+word+connector"),
            ("+skip +spacing + char+", "<u>skip +spacing + char</u>"),
        ],
    )
    def test_match_end_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_multiline(self) -> None:
        assert convert("+multiline\nunderline+") == "+multiline\nunderline+"


class TestInlineQuote:
    def test_basic_conversion(self) -> None:
        assert convert("inside ??some long?? text") == "inside <q>some long</q> text"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("??start string end??", "<q>start string end</q>"),
            ("\n??start string end??\n", "\n<q>start string end</q>\n"),
        ],
    )
    def test_line_endings(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("no ?? space after start??", "no ?? space after start??"),
            ("word??connector?? markup", "word??connector?? markup"),
        ],
    )
    def test_match_start_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("??text ??", "??text ??"),
            ("??word??connector", "??word??connector"),
            ("??skip ??spacing ?? char??", "<q>skip ??spacing ?? char</q>"),
        ],
    )
    def test_match_end_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_multiline(self) -> None:
        assert convert("??multiline\nunderline??") == "??multiline\nunderline??"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("??some????text??", "<q>some</q> <q>text</q>"),
            ("??some??   ??text??", "<q>some</q>   <q>text</q>"),
            ("????text????", "??<q>text</q>??"),
            ("????some????????text????", "??<q>some</q>????<q>text</q>??"),
        ],
    )
    def test_adjacent_tokens(self, src: str, expected: str) -> None:
        assert convert(src) == expected


class TestSuperscript:
    def test_basic_conversion(self) -> None:
        assert convert("inside ^some long^ text") == "inside <sup>some long</sup> text"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("^start string end^", "<sup>start string end</sup>"),
            ("\n^start line end^\n", "\n<sup>start line end</sup>\n"),
        ],
    )
    def test_line_endings(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("no ^ space after start^", "no ^ space after start^"),
            ("word^connector^ markup", "word^connector^ markup"),
        ],
    )
    def test_match_start_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("^text ^", "^text ^"),
            ("^word^connector", "^word^connector"),
            ("^skip ^spacing ^ char^", "<sup>skip ^spacing ^ char</sup>"),
        ],
    )
    def test_match_end_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_multiline(self) -> None:
        assert convert("^multiline\nunderline^") == "^multiline\nunderline^"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("^some^^text^", "<sup>some</sup> <sup>text</sup>"),
            ("^some^   ^text^", "<sup>some</sup>   <sup>text</sup>"),
            ("^^text^^", "^<sup>text</sup>^"),
            ("^^some^^^^text^^", "^<sup>some</sup>^^<sup>text</sup>^"),
        ],
    )
    def test_adjacent_tokens(self, src: str, expected: str) -> None:
        assert convert(src) == expected


class TestSubscript:
    def test_basic_conversion(self) -> None:
        assert convert("inside ~some long~ text") == "inside <sub>some long</sub> text"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("~start string end~", "<sub>start string end</sub>"),
            ("\n~start line end~\n", "\n<sub>start line end</sub>\n"),
        ],
    )
    def test_line_endings(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("no ~ space after start~", "no ~ space after start~"),
            ("word~connector~ markup", "word~connector~ markup"),
        ],
    )
    def test_match_start_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("~text ~", "~text ~"),
            ("~word~connector", "~word~connector"),
            ("~skip ~spacing ~ char~", "<sub>skip ~spacing ~ char</sub>"),
        ],
    )
    def test_match_end_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_multiline(self) -> None:
        assert convert("~multiline\nunderline~") == "~multiline\nunderline~"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("~some~~text~", "<sub>some</sub> <sub>text</sub>"),
            ("~some~   ~text~", "<sub>some</sub>   <sub>text</sub>"),
            ("~~text~~", "~<sub>text</sub>~"),
            ("~~some~~~~text~~", "~<sub>some</sub>~~<sub>text</sub>~"),
        ],
    )
    def test_adjacent_tokens(self, src: str, expected: str) -> None:
        assert convert(src) == expected


class TestColor:
    def test_color_value(self) -> None:
        assert (
            convert("start {color:#0077ff}hex color{color} text") == 'start <font color="#0077ff">hex color</font> text'
        )
        assert convert("start {color:red}named color{color} text") == 'start <font color="red">named color</font> text'
        assert (
            convert("start {color:rgba(255, 127, 63, 0.3)}rgba color{color} text")
            == 'start <font color="#ff7f3f">rgba color</font> text'
        )

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("{color:rgba(255,0,0,1)}x{color}", '<font color="#ff0000">x</font>'),
            ("{color:rgba(0,255,0,1)}x{color}", '<font color="#00ff00">x</font>'),
            ("{color:rgba(0,0,255,1)}x{color}", '<font color="#0000ff">x</font>'),
            ("{color:rgba(0,0,0,1)}x{color}", '<font color="#000000">x</font>'),
        ],
    )
    def test_rgba_zero_padding(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_line_endings(self) -> None:
        assert convert("{color:#0077ff}colored{color}") == '<font color="#0077ff">colored</font>'
        assert convert("\n{color:#0077ff}colored{color}\n") == '\n<font color="#0077ff">colored</font>\n'

    def test_empty_text(self) -> None:
        assert convert("{color:#0077ff} {color}") == " "
        assert convert("{color:black}\n{color}") == "\n"

    def test_multiline(self) -> None:
        assert (
            convert(
                """
        {color:red}
            look ma, red text!
        {color}
        """,
            )
            == """
        <font color="red">
            look ma, red text!
        </font>
        """
        )


class TestQuote:
    def test_basic_conversion(self) -> None:
        assert convert("bq. Some quote") == "> Some quote"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("  bq. Some quote", "  > Some quote"),
            ("text  bq. Some quote", "text  bq. Some quote"),
        ],
    )
    def test_match_start_conditions(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_adjacent_text(self) -> None:
        assert (
            convert(
                """
Preceding line
bq. First quote
bq. Second quote
Next line
""",
            )
            == """
Preceding line
> First quote
> Second quote

Next line
"""
        )


class TestBlockQuote:
    def test_basic_conversion(self) -> None:
        assert (
            convert(
                """
{quote}
    here is quotable
        content to be quoted
{quote}
""",
            )
            == """
> here is quotable
> content to be quoted
"""
        )


class TestMonospaced:
    def test_basic_conversion(self) -> None:
        assert convert("{{some text inside}}") == "`some text inside`"

    @pytest.mark.parametrize(
        "src,expected",
        [
            # The Jira editor separates "{{" and "}}" from the text with "{}".
            ("{{{}code{}}}", "`code`"),
            ("in {{{}GET /user/:id{}}}, then", "in `GET /user/:id`, then"),
            ("{{{}a{}}} and {{b}}", "`a` and `b`"),
            ("{{a {} b}}", "`a {} b`"),
            ("{{a}}}", "`a`}"),
            ("{{}}", "{{}}"),
            # Only a pair of separators is dropped: a literal "{}" in code stays.
            ("{{{}.format(x)}}", "`{}.format(x)`"),
            ("{{x = {}}}", "`x = {`}"),
            ("{{map[string]interface{}}}", "`map[string]interface{`}"),
        ],
    )
    def test_empty_brace_separators(self, src: str, expected: str) -> None:
        assert convert(src) == expected


class TestBraceTokens:
    @pytest.mark.parametrize(
        "src,expected",
        [
            ("inside {*}some long{*} text", "inside **some long** text"),
            ("{-}del{-} {+}ins{+}", "~~del~~ <u>ins</u>"),
            ("{??}cite{??} {^}sup{^} {~}sub{~}", "<q>cite</q> <sup>sup</sup> <sub>sub</sub>"),
            ("{_}em{_}", "*em*"),
            ("{*}Источник{*}: текст", "**Источник**: текст"),
        ],
    )
    def test_basic_conversion(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("foo{*}bar{*}baz", "foo**bar**baz"),
            ("Шаг{*}1{*}: готово", "Шаг**1**: готово"),
            ("a{-}b{-}c", "a~~b~~c"),
            # "_" does not emphasize inside a word in CommonMark.
            ("foo{_}bar{_}baz", "foo*bar*baz"),
        ],
    )
    def test_inside_word(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_inside_word_next_to_punctuation(self) -> None:
        # Known limitation (README): CommonMark does not close "**" that follows
        # punctuation and precedes a letter, so this renders without bold.
        assert convert("{*}Статус:{*}открыт") == "**Статус:**открыт"

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("{*}x*", r"{\*}x\*"),
            ("*x{*}", r"\*x{\*}"),
            ("a {*}b\nc{*}", "a {\\*}b\nc{\\*}"),
            # Overlapping effects of different kinds: the second pair stays.
            ("{*}a {-}b{*} c{-}", "**a {-}b** c{-}"),
        ],
    )
    def test_not_an_effect(self, src: str, expected: str) -> None:
        # Mixed forms and line breaks: not an effect, "*" is escaped as usual.
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("{*}{*}", ""),
            ("text.{+}{+}\n", "text.\n"),
            ("x {*} y {*} z", "x  **y**  z"),
        ],
    )
    def test_empty_and_padded(self, src: str, expected: str) -> None:
        # Markdown quotes must touch the text; an empty effect is dropped.
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("{*}{_}both{_}{*}", "***both***"),
            ("{color:red}{*}r{*}{color}", '<font color="red">**r**</font>'),
            ("|{*}a{*}|b|", "|**a**|b|\n|---|---|\n"),
            ("* item {*}b{*}", "- item **b**"),
            ("{*}see [~ivan.petrov]{*}", "**see @ivan.petrov**"),
        ],
    )
    def test_nested_and_in_blocks(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("{code}a {*}b{*}{code}", "```\na {*}b{*}\n```"),
            ("{noformat}{*}b{*}{noformat}", "```\n{*}b{*}\n```"),
        ],
    )
    def test_code_is_untouched(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    def test_custom_effects(self) -> None:
        class HtmlBold(Bold):
            QUOTE_CHAR = "<b>"
            END_QUOTE_CHAR = "</b>"

        class OnlyBold(BraceEffect):
            EFFECTS = (HtmlBold,)

        elements = MarkupElements()
        elements.replace(BraceEffect, OnlyBold)
        assert convert("a{*}b{*}c {-}d{-}", elements=elements) == "a<b>b</b>c {-}d{-}"

    def test_without_brace_effect(self) -> None:
        elements = MarkupElements()
        elements.remove(BraceEffect)
        assert convert("a{*}b{*}c", elements=elements) == r"a{\*}b{\*}c"


class TestEmphasis:
    @pytest.mark.parametrize(
        "src,expected",
        [
            ("_em_ text", "_em_ text"),
            ("_*bold* inside_", "_**bold** inside_"),
            ("snake_case_name", "snake_case_name"),
            ("_ not em_", "_ not em_"),
            ("__init__.py", "__init__.py"),
            ("see __init__.py now", "see __init__.py now"),
            ("_private_var", "_private_var"),
            ("_a__b_", "_a__b_"),
            ("x _y_z", "x _y_z"),
        ],
    )
    def test_plain_form(self, src: str, expected: str) -> None:
        assert convert(src) == expected

    @pytest.mark.parametrize(
        "src,expected",
        [
            ("_a -b- c_", "_a ~~b~~ c_"),
            ("-a _b_ c-", "~~a _b_ c~~"),
            ("_a-b_", "_a-b_"),
        ],
    )
    def test_with_strikethrough(self, src: str, expected: str) -> None:
        assert convert(src) == expected
