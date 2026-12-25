import ast
import getpass
from pathlib import Path

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.library import Library, defined_in
from typethon.syntax.arguments import given_arguments
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import is_none

MODULE, IO = "getpass", "io"
STREAM, ECHO = "stream", "echo_char"
PARAMS = ("prompt", STREAM)
SHOWS_NOTHING = "`getpass.getpass` shows nothing while the password is typed"
FALLBACK = "passwd = fallback_getpass(prompt, stream)"


def names_stream(call: ast.Call) -> bool:
    echo = next((kw for kw in call.keywords if kw.arg == ECHO), None)
    if echo is not None:
        raise error_at(echo.value, Code.INVALID_ARGUMENTS, SHOWS_NOTHING, help_only(f"leave `{ECHO}` out"))
    given = given_arguments(call, PARAMS, "getpass.getpass")
    if STREAM in given and is_none(given[STREAM]):
        del given[STREAM]
    call.args = []
    call.keywords = [placed(ast.keyword(name, value), value) for name, value in given.items()]
    return STREAM in given


def warning_line() -> int:
    lines = Path(getpass.__file__).read_text().splitlines()
    return max((n for n, line in enumerate(lines, 1) if line.strip() == FALLBACK), default=0)


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={"LINE": warning_line(), "SOURCE_LINE": FALLBACK},
    overloads={"getpass": (("getpass_to", names_stream),)},
    same_as={name: (IO, name) for name in ("TextIO", "TextIOWrapper", "text_lines")},
)
