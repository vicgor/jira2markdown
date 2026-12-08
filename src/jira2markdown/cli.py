import signal
import sys
from importlib.metadata import version as _pkg_version
from pathlib import Path  # noqa: TC003
from typing import Annotated

try:
    import typer
except ImportError as exc:
    raise SystemExit(
        "The jira2markdown CLI requires extra dependencies.\nInstall them with: pip install jira2markdown[cli]",
    ) from exc

from jira2markdown import convert

# Let the OS handle SIGPIPE (e.g. jira2markdown -f big.txt | head)
# instead of Python printing an unhandled BrokenPipeError traceback.
# Windows has no SIGPIPE. A sys.platform check, not try/except
# AttributeError, so that mypy on Windows also knows the branch is skipped.
if sys.platform != "win32":
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(_pkg_version("jira2markdown"))
        raise typer.Exit


def _decode_utf8(data: bytes, error: str, param_hint: str | None = None) -> str:
    """Decode input as UTF-8 whatever the locale or console encoding is.

    On Windows those are cp1251/cp1252/... and would garble UTF-8 exports
    from Jira. "utf-8-sig" also drops a BOM (Notepad writes one). Newlines
    are translated as text mode does, so CRLF input still parses line by line.
    """
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise typer.BadParameter(f"{error} ({exc})", param_hint=param_hint) from exc
    return text.replace("\r\n", "\n").replace("\r", "\n")


def main(
    text: Annotated[str | None, typer.Argument(help="Jira markup text to convert")] = None,
    file: Annotated[Path | None, typer.Option("-f", "--file", help="File containing Jira markup")] = None,
    output: Annotated[Path | None, typer.Option("-o", "--output", help="Write output to file")] = None,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Show version and exit",
            show_default=False,
        ),
    ] = False,
) -> None:
    """Convert Jira markup to Markdown."""
    if text is not None and file is not None:
        raise typer.BadParameter("Use either TEXT or --file, not both")

    if text is not None:
        content = text
    elif file is not None:
        try:
            data = file.read_bytes()
        except FileNotFoundError:
            raise typer.BadParameter(f"File not found: {file}", param_hint="'--file'")
        content = _decode_utf8(data, f"File is not valid UTF-8: {file}", param_hint="'--file'")
    elif not sys.stdin.isatty():
        # The raw bytes, not sys.stdin.read(): that decodes a pipe with the
        # console code page on Windows. No .buffer if stdin was replaced.
        buffer = getattr(sys.stdin, "buffer", None)
        if buffer is None:
            content = sys.stdin.read()
        else:
            content = _decode_utf8(buffer.read(), "Input from stdin is not valid UTF-8")
    else:
        raise typer.BadParameter("Provide TEXT, --file, or pipe input via stdin")

    result = convert(content)
    if output is not None:
        try:
            output.write_text(result, encoding="utf-8")
        except OSError as exc:
            raise typer.BadParameter(f"Cannot write to {output}: {exc}", param_hint="'--output'") from exc
    else:
        typer.echo(result, nl=False)


def cli() -> None:
    typer.run(main)


if __name__ == "__main__":
    cli()
