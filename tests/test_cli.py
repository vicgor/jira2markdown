import os
import re
import subprocess
import sys
from pathlib import Path

import typer
from typer.testing import CliRunner

from jira2markdown.cli import main

app = typer.Typer()
app.command()(main)

# Typer's CliRunner merges stderr into output (mix_stderr is not supported).
# Error messages are checked via result.output; BadParameter still writes to
# stderr in a real terminal — this is a test-runner limitation, not a UX regression.
runner = CliRunner()


def strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


class TestInlineText:
    def test_bold(self) -> None:
        result = runner.invoke(app, ["*bold*"])
        assert result.exit_code == 0
        assert result.output == "**bold**"

    def test_heading(self) -> None:
        result = runner.invoke(app, ["h1. Title"])
        assert result.exit_code == 0
        assert result.output == "# Title"

    def test_link(self) -> None:
        result = runner.invoke(app, ["[Example|http://example.com]"])
        assert result.exit_code == 0
        assert result.output == "[Example](http://example.com)"


class TestFileInput:
    def test_basic(self, tmp_path: Path) -> None:
        f = tmp_path / "input.txt"
        f.write_text("*bold*")
        result = runner.invoke(app, ["-f", str(f)])
        assert result.exit_code == 0
        assert result.output == "**bold**"

    def test_multiline(self, tmp_path: Path) -> None:
        f = tmp_path / "input.txt"
        f.write_text("h1. Title\n*bold*")
        result = runner.invoke(app, ["--file", str(f)])
        assert result.exit_code == 0
        assert result.output == "# Title\n**bold**"


class TestFileEncoding:
    def test_utf8_cyrillic(self, tmp_path: Path) -> None:
        f = tmp_path / "input.txt"
        f.write_bytes("h1. Привет\n*жирный*".encode())
        result = runner.invoke(app, ["-f", str(f)])
        assert result.exit_code == 0
        assert result.output == "# Привет\n**жирный**"

    def test_utf8_bom_is_stripped(self, tmp_path: Path) -> None:
        # Notepad on Windows saves UTF-8 with a BOM; it must not hide the heading.
        f = tmp_path / "input.txt"
        f.write_bytes(b"\xef\xbb\xbf" + "h1. Заголовок".encode())
        result = runner.invoke(app, ["-f", str(f)])
        assert result.exit_code == 0
        assert result.output == "# Заголовок"

    def test_crlf_newlines(self, tmp_path: Path) -> None:
        f = tmp_path / "input.txt"
        f.write_bytes(b"h1. Title\r\n*bold*")
        result = runner.invoke(app, ["-f", str(f)])
        assert result.exit_code == 0
        assert result.output == "# Title\n**bold**"

    def test_not_utf8_reports_error(self, tmp_path: Path) -> None:
        f = tmp_path / "input.txt"
        f.write_bytes("*жирный*".encode("cp1251"))
        result = runner.invoke(app, ["-f", str(f)])
        output = strip_ansi(result.output)
        assert result.exit_code == 2
        assert "not valid UTF-8" in output
        assert "input.txt" in output

    def test_does_not_depend_on_locale_encoding(self, tmp_path: Path) -> None:
        # Reading with the locale's default encoding breaks UTF-8 files on
        # Windows (cp1251, cp1252, ...). EncodingWarning flags any such read
        # whatever the locale of the machine running the tests.
        f = tmp_path / "input.txt"
        f.write_bytes("*жирный*".encode())
        out = tmp_path / "out.md"
        proc = subprocess.run(
            [
                sys.executable,
                "-X",
                "warn_default_encoding",
                "-W",
                "error::EncodingWarning",
                "-m",
                "jira2markdown.cli",
                "-f",
                str(f),
                "-o",
                str(out),
            ],
            capture_output=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr.decode(errors="replace")
        assert out.read_bytes() == "**жирный**".encode()


class TestStdinInput:
    def test_basic(self) -> None:
        result = runner.invoke(app, [], input="*bold*")
        assert result.exit_code == 0
        assert result.output == "**bold**"

    def test_multiline(self) -> None:
        result = runner.invoke(app, [], input="h1. Title\n*bold*")
        assert result.exit_code == 0
        assert result.output == "# Title\n**bold**"


class TestStdinEncoding:
    def test_utf8_cyrillic(self) -> None:
        result = runner.invoke(app, [], input="h1. Привет\n*жирный*".encode())
        assert result.exit_code == 0
        assert result.output == "# Привет\n**жирный**"

    def test_utf8_bom_is_stripped(self) -> None:
        result = runner.invoke(app, [], input=b"\xef\xbb\xbf" + "h1. Заголовок".encode())
        assert result.exit_code == 0
        assert result.output == "# Заголовок"

    def test_crlf_newlines(self) -> None:
        result = runner.invoke(app, [], input=b"h1. Title\r\n*bold*")
        assert result.exit_code == 0
        assert result.output == "# Title\n**bold**"

    def test_not_utf8_reports_error(self) -> None:
        result = runner.invoke(app, [], input="*жирный*".encode("cp1251"))
        assert result.exit_code == 2
        assert "not valid UTF-8" in strip_ansi(result.output)

    def test_does_not_depend_on_stdin_encoding(self, tmp_path: Path) -> None:
        # A pipe is decoded with the console code page on Windows; force a
        # non-UTF-8 one so the check holds on any machine.
        out = tmp_path / "out.md"
        proc = subprocess.run(
            [sys.executable, "-m", "jira2markdown.cli", "-o", str(out)],
            input="*жирный*".encode(),
            capture_output=True,
            check=False,
            env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        )
        assert proc.returncode == 0, proc.stderr.decode(errors="replace")
        assert out.read_bytes() == "**жирный**".encode()


class TestMutuallyExclusive:
    def test_text_and_file_fails(self, tmp_path: Path) -> None:
        f = tmp_path / "input.txt"
        f.write_text("*bold*")
        result = runner.invoke(app, ["*bold*", "-f", str(f)])
        assert result.exit_code != 0
        assert "Use either TEXT or --file" in strip_ansi(result.output)


class TestErrorHandling:
    def test_file_not_found(self) -> None:
        result = runner.invoke(app, ["-f", "/nonexistent/path.txt"])
        assert result.exit_code != 0
        assert "File not found" in strip_ansi(result.output)

    def test_file_not_found_shows_path(self) -> None:
        result = runner.invoke(app, ["-f", "/nonexistent/path.txt"])
        # The CLI prints the parsed Path: backslashes on Windows.
        assert str(Path("/nonexistent/path.txt")) in strip_ansi(result.output)


class TestOutputFlag:
    def test_writes_to_file(self, tmp_path: Path) -> None:
        out = tmp_path / "out.md"
        result = runner.invoke(app, ["*bold*", "-o", str(out)])
        assert result.exit_code == 0
        assert out.read_text() == "**bold**"

    def test_long_flag(self, tmp_path: Path) -> None:
        out = tmp_path / "out.md"
        result = runner.invoke(app, ["*bold*", "--output", str(out)])
        assert result.exit_code == 0
        assert out.read_text() == "**bold**"

    def test_output_no_stdout(self, tmp_path: Path) -> None:
        out = tmp_path / "out.md"
        result = runner.invoke(app, ["*bold*", "-o", str(out)])
        assert result.output == ""

    def test_file_input_with_output(self, tmp_path: Path) -> None:
        src = tmp_path / "input.txt"
        src.write_text("h1. Title\n*bold*")
        out = tmp_path / "out.md"
        result = runner.invoke(app, ["-f", str(src), "-o", str(out)])
        assert result.exit_code == 0
        assert out.read_text() == "# Title\n**bold**"

    def test_output_unwritable(self) -> None:
        result = runner.invoke(app, ["*bold*", "-o", "/nonexistent/dir/out.md"])
        assert result.exit_code != 0
        assert "Cannot write to" in strip_ansi(result.output)


class TestHelpOutput:
    def test_help(self) -> None:
        result = runner.invoke(app, ["--help"])
        output = strip_ansi(result.output)
        assert result.exit_code == 0
        assert "Jira markup" in output
        assert "--file" in output
        assert "--output" in output
