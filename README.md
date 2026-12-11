# jira2markdown

> Based on [catcombo/jira2markdown](https://github.com/catcombo/jira2markdown) by Evgeniy Krysanov and developed independently for [jira-cli](https://github.com/vicgor/jira-cli): stricter typing, `uv` packaging, a `Typer`-based CLI, and a grammar cache with a plain-text fast path. This project is not published to PyPI: the `jira2markdown` package there is the original project.

`jira2markdown` converts [Jira markup](https://jira.atlassian.com/secure/WikiRendererHelpAction.jspa?section=all) to [Markdown](https://spec.commonmark.org/) using parsing expression grammars (pyparsing). The Markdown output follows the [CommonMark specification](https://spec.commonmark.org/) with extensions, making it compatible with YouTrack, GitHub, GitLab, and most other Markdown renderers.

---

## Table of Contents

- [Requirements](#requirements)
- [Installation](#installation)
- [Command Line Tool](#command-line-tool)
- [Python API](#python-api)
- [Customization](#customization)
- [Conversion Tables](#conversion-tables)
  - [Headings](#headings)
  - [Text Effects](#text-effects)
  - [Text Breaks](#text-breaks)
  - [Links](#links)
  - [Lists](#lists)
  - [Images](#images)
  - [Tables](#tables)
  - [Advanced Formatting](#advanced-formatting)
- [Development](#development)
- [Running Tests](#running-tests)

---

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (recommended for dependency management)

---

## Installation

Install from a git tag of this repository. The examples use `0.10.0`; replace it with the latest tag from [CHANGELOG.md](CHANGELOG.md) or the [tags list](https://github.com/vicgor/jira2markdown/tags). The `cli` extra adds the `jira2markdown` command.

### Via uv (recommended)

```bash
uv add git+https://github.com/vicgor/jira2markdown --tag 0.10.0
```

This records the tag in `[tool.uv.sources]`. Add `--extra cli` to get the command as well.

### Via pip

```bash
pip install "jira2markdown @ git+https://github.com/vicgor/jira2markdown@0.10.0"
```

### As a command-line tool

```bash
uv tool install "jira2markdown[cli] @ git+https://github.com/vicgor/jira2markdown@0.10.0"
```

---

## Command Line Tool

Three input modes are supported:

```bash
# 1. Inline text argument
jira2markdown "{quote}So many books, so little time{quote}"

# 2. File input (UTF-8, with or without a BOM)
jira2markdown -f path/to/file.txt

# 3. Stdin (pipe, UTF-8)
echo "{quote}So many books, so little time{quote}" | jira2markdown
```

---

## Python API

```python
from jira2markdown import convert

# Basic conversion
convert("Some *Jira text* formatting [example|https://example.com].")
# >>> Some **Jira text** formatting [example](https://example.com).

# User mention mapping: Jira account id → username
convert(
    "[Winston Smith|~accountid:internal-id] woke up with the word 'Shakespeare' on his lips",
    usernames={"internal-id": "winston"},
)
# >>> @winston woke up with the word 'Shakespeare' on his lips
```

---

## Customization

Pass a custom `MarkupElements` list to control which elements are converted:

```python
from jira2markdown import convert
from jira2markdown.elements import MarkupElements
from jira2markdown.markup.links import Link
from jira2markdown.markup.text_effects import Bold

# Only Bold and Link tokens will be converted
elements = MarkupElements([Link, Bold])
convert("Some Jira text here", elements=elements)
```

> **Note:** The order of elements matters — elements match top-to-bottom, and the first match wins. An element whose syntax starts like a built-in one (`[` of `Link`, `Mention` and `Attachment`; `{` of the blocks; `!` of `Image`; `*`, `-` of the text effects and lists) must come before it, or it never matches: put it there with `insert_before`.

Use `insert_before` / `insert_after` / `replace` / `remove` to change individual elements in the default list (each raises `ValueError` if the given element is not in the list):

```python
from jira2markdown import convert
from jira2markdown.elements import MarkupElements
from jira2markdown.markup.base import AbstractMarkup
from jira2markdown.markup.links import Link
from jira2markdown.markup.text_effects import Color

class CustomColor(Color):
    ...

class MyElement(AbstractMarkup):
    ...

elements = MarkupElements()
elements.replace(Color, CustomColor)
elements.insert_after(Link, MyElement)
convert("Some Jira text here", elements=elements)
```

Text effects in the brace form (`{*}bold{*}`) are converted by one element, `BraceEffect`, which takes the Markdown quotes from the effect classes in `BraceEffect.EFFECTS`. Replacing `Bold` does not change it: replace `BraceEffect` too, with a subclass that lists your class.

```python
from jira2markdown.markup.text_effects import Bold, BraceEffect, Emphasis, Strikethrough

class HtmlBold(Bold):
    QUOTE_CHAR = "<b>"
    END_QUOTE_CHAR = "</b>"

class MyBraceEffect(BraceEffect):
    EFFECTS = (HtmlBold, Strikethrough, Emphasis)  # other brace tokens stay as is

elements = MarkupElements()
elements.replace(Bold, HtmlBold)
elements.replace(BraceEffect, MyBraceEffect)
```

Only the quote attributes are used (`QUOTE_CHAR`, `END_QUOTE_CHAR`, `BRACE_QUOTE_CHAR`, `BRACE_END_QUOTE_CHAR`), not an overridden `action()`.

### Caching and the plain-text fast path

`convert()` builds the grammar once per element list and keeps it in a small LRU cache, so repeated calls are cheap. Changing a `MarkupElements` list (`replace`, `insert_before`, `insert_after`, `remove`) gives a new cache key automatically; if you change an element class in place, call `jira2markdown.parser.clear_cache()`.

`usernames` are not part of the grammar: they belong to the call, so a new mapping on every call costs nothing extra. A custom element reads them as `self.usernames` in its `action`; in `expr` they are not known yet, because the grammar is built once for all calls. When a call passes no `usernames`, `self.usernames` is what the element was constructed with, so an element or a `MarkupElements` subclass may still supply its own mapping; `usernames` given to `convert()` take precedence over it.

Each call parses with a grammar of its own. Concurrent calls from several threads, and a nested `convert()` called from an element's `action`, take another grammar from a small pool for the element list instead of waiting for each other; the pool builds one more when none is free and keeps up to `jira2markdown.parser.GRAMMAR_POOL_SIZE` (4) idle ones. A default grammar takes about 3 MB and ~60 ms to build; if you run more threads than that at once, raise `GRAMMAR_POOL_SIZE` so bursts do not rebuild the extra grammars.

Text that cannot contain any markup is returned without parsing. For this, every element declares a `trigger()` regex that matches wherever the element could start. It is a necessary condition: if the trigger finds nothing in the text, the element must not be able to match anywhere. A custom element that defines its own grammar should declare one too:

```python
from pyparsing import ParserElement

from jira2markdown.markup.base import AbstractMarkup


class MyElement(AbstractMarkup):
    @classmethod
    def trigger(cls) -> str | None:
        return r"@@"  # must match wherever `expr` could match

    @property
    def expr(self) -> ParserElement: ...
```

Without a trigger (the default `None`) the fast path is turned off for that element list and every text is parsed, exactly as before.

A trigger is used only if it is declared in the class that defines the element's grammar or in a subclass of it. The grammar is shaped by three members:

- `expr`: the pyparsing expression itself;
- `get_ignore_expr`: the expressions skipped inside quoted elements (bold, strikethrough, etc.);
- `__init__`: list elements pass their bullet tokens to the base class through it.

A subclass that overrides any of them must declare its own `trigger()`; otherwise the inherited trigger is ignored and the fast path is turned off for its element list. Subclasses that override only `action` keep the parent trigger, so replacing the output of a built-in element (as in `CustomColor` above) does not slow anything down.

> **Warning:** only those three members are checked. If a subclass changes what the element matches through anything else (a helper method called from the parent's `expr`, or a class attribute that the parent's `expr` reads but its `trigger()` does not), it keeps the parent trigger. When the new grammar can match text the parent trigger does not find, `convert()` silently returns that text unconverted. Override `trigger()` in such subclasses, or return `None` from it to turn the fast path off.

All triggers of an element list are joined into one regex, so a trigger must be a self-contained pattern. Use scoped inline flags (`(?i:foo)`), not global ones (`(?i)foo`); an unusable trigger raises `ValueError` naming the element on the first `convert()` call.

#### Mutable state in custom elements

A cached grammar reuses the same element instances across `convert()` calls. In 0.7.0 and earlier every call created fresh instances, so state kept on an element (a counter, a list of collected items) started clean each time; now it carries over to the next call. Register such state with `track_state()`: any object with a `reset()` method passed to it while the grammar is built is reset before every `convert()` call.

```python
from pyparsing import Forward, Literal, ParserElement, ParseResults

from jira2markdown.markup.base import AbstractMarkup, track_state


class FootnoteCounter:
    def __init__(self) -> None:
        self.value = 0
        track_state(self)

    def reset(self) -> None:
        self.value = 0


class Footnote(AbstractMarkup):
    def __init__(
        self,
        inline_markup: Forward,
        markup: Forward,
        usernames: dict[str, str] | None = None,
    ) -> None:
        super().__init__(inline_markup=inline_markup, markup=markup, usernames=usernames)
        self.counter = FootnoteCounter()

    @classmethod
    def trigger(cls) -> str | None:
        return r"\(\*\)"

    def action(self, tokens: ParseResults) -> str:
        self.counter.value += 1
        return f"[^{self.counter.value}]"

    @property
    def expr(self) -> ParserElement:
        return Literal("(*)").set_parse_action(self.action)
```

Without `track_state()` the second `convert("a (*) b (*)", elements=MarkupElements([Footnote]))` would return `a [^3] b [^4]` instead of `a [^1] b [^2]`. Built-in elements already register their state (list indentation).

A few details:

- `track_state()` only registers objects created while the grammar is built (in `__init__` or `expr`). An object created lazily inside `action` is not registered and is not reset.
- A nested `convert()` called from an element's `action` with the same element list parses with another grammar from the pool, so it does not reset the state of the outer call. The same holds for concurrent calls from other threads.
- Whitespace is significant in Jira markup, so pyparsing's default whitespace skipping is turned off while a grammar is built, and only then: other pyparsing grammars in the process are not affected. The default is process-wide, so during a build (~60 ms) pyparsing code in another thread would see it turned off too. Create pyparsing expressions in `__init__` or `expr`; one created later, in `action`, skips leading whitespace unless you call `leave_whitespace()` on it.
- A `MarkupElements` subclass that overrides `expr` is never cached: its grammar may depend on instance attributes, so it is built for every call, as in 0.7.0.

---

## Conversion Tables

### Headings

| Jira | Markdown |
|------|----------|
| `h1. Biggest heading` | `# Biggest heading` |
| `h2. Bigger heading` | `## Bigger heading` |
| `h3. Big heading` | `### Big heading` |
| `h4. Normal heading` | `#### Normal heading` |
| `h5. Small heading` | `##### Small heading` |
| `h6. Smallest heading` | `###### Smallest heading` |

### Text Effects

| Jira | Markdown |
|------|----------|
| `*strong*` | `**strong**` |
| `_emphasis_` | `_emphasis_` |
| `??citation??` | `<q>citation</q>` |
| `-deleted-` | `~~deleted~~` |
| `+inserted+` | `<u>inserted</u>` |
| `^superscript^` | `<sup>superscript</sup>` |
| `~subscript~` | `<sub>subscript</sub>` |
| `foo{*}bar{*}baz` (brace form, also inside a word) | `foo**bar**baz` |
| `foo{_}bar{_}baz` | `foo*bar*baz` |
| `{{monospaced}}` | `` `monospaced` `` |
| `{{{}monospaced{}}}` (empty `{}` separators) | `` `monospaced` `` |
| `bq. Some block quoted text` | `> Some block quoted text` |
| `{quote}Content{quote}` | `> Content` |
| `{color:red}red text!{color}` | `<font color="red">red text!</font>` |

The brace form (`{*}`, `{-}`, `{+}`, `{_}`, `{??}`, `{^}`, `{~}`) is converted by `BraceEffect`. Its limitations:

- Inside a word, Markdown ignores `**` / `*` / `~~` next to punctuation: `{*}Статус:{*}открыт` gives `**Статус:**открыт`, which most renderers show without bold.
- Effects of different kinds must not overlap: in `{*}a {-}b{*} c{-}` the `{-}` pair is left as is.

### Text Breaks

| Jira | Markdown |
|------|----------|
| `\\` | Line break |
| `---` | `—` |
| `--` | `–` |

### Links

| Jira | Markdown |
|------|----------|
| `[#anchor]` | Not converted |
| `[^attachment.ext]` | `[attachment.ext](attachment.ext)` |
| `[^report (2).xlsx]` | `[report (2).xlsx](<report (2).xlsx>)` |
| `[http://www.example.com]` | `<http://www.example.com>` |
| `[Example\|http://example.com]` | `[Example](http://example.com)` |
| `http://example.com/-path-` (bare URL) | Unchanged: text effects are not applied inside it |
| `[mailto:box@example.com]` | `<box@example.com>` |
| `[file:///c:/temp/foo.txt]` | Not converted |
| `{anchor:anchorname}` | Not converted |
| `[~username]` | `@username` |

### Lists

<table>
<tr><th>Jira</th><th>Markdown</th></tr>
<tr>
<td>

```
* some
* bullet
** indented
** bullets
* points
```
</td>
<td>

```
- some
- bullet
  - indented
  - bullets
- points
```
</td>
</tr>
<tr>
<td>

```
# a
# numbered
# list
```
</td>
<td>

```
1. a
1. numbered
1. list
```
</td>
</tr>
<tr>
<td>

```
# a
# numbered
#* with
#* nested
#* bullet
# list
```
</td>
<td>

```
1. a
1. numbered
   - with
   - nested
   - bullet
1. list
```
</td>
</tr>
<tr>
<td>

```
* a
* bulleted
*# with
*# nested
*# numbered
* list
```
</td>
<td>

```
- a
- bulleted
  1. with
  1. nested
  1. numbered
- list
```
</td>
</tr>
</table>

### Images

<table>
<tr><th>Jira</th><th>Markdown</th></tr>
<tr>
<td>

```
!image.jpg!
!image.jpg|thumbnail!
!image.gif|align=right, vspace=4!
```
</td>
<td>

```
![image.jpg](image.jpg)
```
</td>
</tr>
<tr>
<td>

```
!image.jpg|width=300, height=200!
```
</td>
<td>

```
![image.jpg](image.jpg){width=300 height=200}
```
</td>
</tr>
</table>

### Tables

<table>
<tr><th>Jira</th><th>Markdown</th></tr>
<tr>
<td>

```
||heading 1||heading 2||heading 3||
|col A1|col A2|col A3|
|col B1|col B2|col B3|
```
</td>
<td>

```
|heading 1|heading 2|heading 3|
|---|---|---|
|col A1|col A2|col A3|
|col B1|col B2|col B3|
```
</td>
</tr>
</table>

### Advanced Formatting

<table>
<tr><th>Jira</th><th>Markdown</th></tr>
<tr>
<td>

```
{noformat}
preformatted piece of text
 so *no* further _formatting_ is done here
{noformat}
```
</td>
<td>

````
```
preformatted piece of text
 so *no* further _formatting_ is done here
```
````
</td>
</tr>
<tr>
<td>

```
{panel:title=My Title}
Some text with a title
{panel}
```
</td>
<td>

```
> **My Title**
> Some text with a title
```
</td>
</tr>
<tr>
<td>

```
{code:xml}
    <test>
        <another tag="attribute"/>
    </test>
{code}
```
</td>
<td>

````
```xml
    <test>
        <another tag="attribute"/>
    </test>
```
````
</td>
</tr>
</table>

---

## Development

This project uses [uv](https://docs.astral.sh/uv/) for dependency management.

```bash
# Clone the repository
git clone https://github.com/vicgor/jira2markdown.git
cd jira2markdown

# Sync dependencies (creates .venv automatically)
uv sync

# Add a runtime dependency
uv add some-package

# Add a dev dependency
uv add --dev some-dev-package
```

### Code Quality

```bash
# Lint
uv run ruff check .

# Format
uv run ruff format .

# Auto-fix lint issues
uv run ruff check --fix .
```

---

## Running Tests

```bash
uv run pytest
```

---

## License

MIT. The original code is Copyright (c) 2023 Evgeniy Krysanov; see [LICENSE](LICENSE).
