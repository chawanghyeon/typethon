import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.syntax.astutil import placed
from typethon.syntax.calls import keyword_values
from typethon.syntax.expressions import is_none, plain_utf8, string_literal

MODULE, OPEN, FILE = "gzip", "open", "GzipFile"
ORDER = ("filename", "mode", "compresslevel", "encoding", "errors", "newline")
FILE_ORDER = (*ORDER[:3], "fileobj")
BYTES, TEXT = ("r", "rb"), ("rt",)
UNKNOWN_MODE = "the mode of a gzip file is a text written out, so the type of what it reads is known"
WRITTEN = help_only('write `mode="rb"` to read bytes or `mode="rt"` to read text')
PACKED = help_only('write `with open(path, "wb") as f:` and in it `f.write(gzip.compress(data))`')
TEXT_OPTIONS = {
    "encoding": (
        "the text of a gzip file is read as UTF-8",
        'read bytes with `mode="rb"` and call `.decode(...)` with the encoding on them',
    ),
    "errors": (
        "the text of a gzip file takes no `errors`: text that is not UTF-8 raises `UnicodeDecodeError`",
        'read bytes with `mode="rb"` and call `.decode("utf-8", errors=...)` on them',
    ),
    "newline": ('a gzip file takes `newline=""` or `newline="\\n"`', "leave `newline` out"),
}


def refused(node: ast.expr, message: str, advice: str) -> CompileError:
    return error_at(node, Code.INVALID_ARGUMENTS, message, help_only(advice))


def given(call: ast.Call, order: tuple[str, ...]) -> dict[str, ast.expr]:
    found = [*zip(order, call.args, strict=False), *keyword_values(call).items()]
    return {name: value for name, value in found if not is_none(value)}


def mode_in(options: dict[str, ast.expr], modes: tuple[str, ...]) -> str:
    mode = options.get("mode")
    if mode is None:
        return BYTES[1]
    text = string_literal(mode)
    if text is None:
        raise error_at(mode, Code.INVALID_ARGUMENTS, UNKNOWN_MODE, WRITTEN)
    if text[:1] in ("w", "x", "a"):
        raise error_at(mode, Code.INVALID_ARGUMENTS, f"a gzip file is only read, so it has no mode `{text}`", PACKED)
    if text not in modes:
        raise error_at(mode, Code.INVALID_ARGUMENTS, f"`{text}` is not a mode of a gzip file", WRITTEN)
    return text


def check_text(name: str, value: ast.expr) -> None:
    if not plain_utf8(name, value):
        raise refused(value, *TEXT_OPTIONS[name])


def reads_text(call: ast.Call) -> bool:
    options = given(call, ORDER)
    if mode_in(options, (*BYTES, *TEXT)) not in TEXT:
        return False
    for name in TEXT_OPTIONS:
        if name in options:
            check_text(name, options[name])
    return True


def reads_path(call: ast.Call) -> bool:
    mode_in(given(call, FILE_ORDER), BYTES)
    return True


def reads_buffer(call: ast.Call) -> bool:
    options = given(call, FILE_ORDER)
    mode_in(options, BYTES)
    if "fileobj" not in options:
        return False
    call.keywords[:0] = [
        placed(ast.keyword(name, value), value) for name, value in zip(FILE_ORDER, call.args, strict=False)
    ]
    call.args = []
    return True
