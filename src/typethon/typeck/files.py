import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.types import (
    BFILE,
    BOOL,
    BYTES,
    FILE,
    GROUP_CLOSE,
    GROUP_KEEP,
    GROUP_OPEN,
    GROUP_TAKE,
    INT,
    NONE,
    STR,
    ListT,
    Mode,
    Type,
)
from typethon.syntax.astutil import placed
from typethon.syntax.calls import reads_bytes
from typethon.syntax.expressions import int_literal, is_none
from typethon.syntax.new_nodes import constants_at
from typethon.typeck.arguments import bound_keywords, read_args, typed_arguments, typed_nth
from typethon.typeck.distinct import read_as_base
from typethon.typeck.method_calls import base_type, changed_in_place, receive
from typethon.typeck.none_arguments import read_or_default
from typethon.typeck.state import FnCtxt
from typethon.typeck.text_methods import codec_number, handler_number

OPENS = {
    "r": Intrinsic.OPEN_READ,
    "w": Intrinsic.OPEN_WRITE,
    "a": Intrinsic.OPEN_APPEND,
    "x": Intrinsic.OPEN_CREATE,
}
BYTES_OPENS = {
    "r": Intrinsic.OPEN_READ_BYTES,
    "w": Intrinsic.OPEN_WRITE_BYTES,
    "a": Intrinsic.OPEN_APPEND_BYTES,
    "x": Intrinsic.OPEN_CREATE_BYTES,
}
UPDATES = {"r": "u", "w": "o", "a": "e", "x": "c"}
WRITES = ("w", "a", "x")
CHOSEN = "chosen"
TWO_KINDS = "one of these modes opens a text file and the other a binary one, which are two types"
UNKNOWN_MODE = "the mode of `open` is written out, so the type of what the file holds is known"
WRITTEN_MODE = help_only(
    'write it in the call, or in this function as the only values of its variable, as `mode = "a" if more else "w"`'
)
OPEN_PARAMS = ["file", "mode", "buffering", "encoding", "errors", "newline"]
FLUSHED = help_only("leave it out, and call `f.flush()` where the text must reach the file")
NEWLINE_SHIFTS = {"\n": 32, "": 96}
OWN_STREAMS = (1, 7, 10)
GROUP_CALLED = (GROUP_OPEN, GROUP_TAKE, GROUP_KEEP, GROUP_CLOSE)
SPECIAL_CALLS = ("open", "input", "$std_stream", "$throw", "$returned", "$stopped", *GROUP_CALLED)
ASKED = ("fileno", "isatty", "readable", "writable", "seekable", "$name", "$enter")
Methods = dict[str, tuple[list[Type], Type, Intrinsic]]
MOVES: Methods = {
    "seek": ([INT], INT, Intrinsic.FILE_SEEK),
    "tell": ([], INT, Intrinsic.FILE_TELL),
    "truncate": ([], INT, Intrinsic.FILE_TRUNCATE),
    "fileno": ([], INT, Intrinsic.FILE_FILENO),
    "isatty": ([], BOOL, Intrinsic.FILE_ISATTY),
    "readable": ([], BOOL, Intrinsic.FILE_READABLE),
    "writable": ([], BOOL, Intrinsic.FILE_WRITABLE),
    "seekable": ([], BOOL, Intrinsic.FILE_SEEKABLE),
    "$name": ([], STR, Intrinsic.FILE_NAME),
    "$enter": ([], NONE, Intrinsic.FILE_ENTER),
}
MOVES_WITH_ARGUMENT: Methods = {
    "seek": ([INT, INT], INT, Intrinsic.FILE_SEEK_FROM),
    "truncate": ([INT], INT, Intrinsic.FILE_TRUNCATE_TO),
}
FILE_METHODS: Methods = {
    **MOVES,
    "$nextline": ([], STR, Intrinsic.FILE_NEXTLINE),
    "read": ([], STR, Intrinsic.FILE_READ),
    "readline": ([], STR, Intrinsic.FILE_READLINE),
    "readlines": ([], ListT(STR), Intrinsic.FILE_READLINES),
    "write": ([STR], INT, Intrinsic.FILE_WRITE),
    "close": ([], NONE, Intrinsic.FILE_CLOSE),
    "flush": ([], NONE, Intrinsic.FILE_FLUSH),
}
BYTES_FILE_METHODS: Methods = {
    **MOVES,
    "$nextline": ([], BYTES, Intrinsic.FILE_NEXTLINE),
    "read": ([], BYTES, Intrinsic.FILE_READ),
    "readline": ([], BYTES, Intrinsic.FILE_READLINE),
    "readlines": ([], ListT(BYTES), Intrinsic.FILE_READLINES_BYTES),
    "write": ([BYTES], INT, Intrinsic.FILE_WRITE),
    "close": ([], NONE, Intrinsic.FILE_CLOSE),
    "flush": ([], NONE, Intrinsic.FILE_FLUSH),
}
FILE_WITH_ARGUMENT: Methods = {
    **MOVES_WITH_ARGUMENT,
    "read": ([INT], STR, Intrinsic.FILE_READ_SOME),
    "readline": ([INT], STR, Intrinsic.FILE_READLINE_SOME),
}
BYTES_FILE_WITH_ARGUMENT: Methods = {
    **MOVES_WITH_ARGUMENT,
    "read": ([INT], BYTES, Intrinsic.FILE_READ_SOME),
    "readline": ([INT], BYTES, Intrinsic.FILE_READLINE_SOME),
}
TEXT_FILE = (FILE, FILE_METHODS, FILE_WITH_ARGUMENT)
BYTES_FILE = (BFILE, BYTES_FILE_METHODS, BYTES_FILE_WITH_ARGUMENT)
OWNED_BY_PYTHON = "an extension module does not own the stdin and stderr of the process, Python does"


def binary_arguments(given: dict[str, ast.expr]) -> None:
    for name in ("encoding", "errors", "newline"):
        if name in given:
            raise error_at(
                given[name],
                Code.INVALID_ARGUMENTS,
                f"a binary file takes no `{name}`, as CPython's `open` raises `ValueError` for it",
                help_only(f"leave `{name}` out, or open the file as text"),
            )


def open_file(cx: FnCtxt, e: ast.Call) -> Type:
    if len(e.args) > len(OPEN_PARAMS):
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`open` takes at most {len(OPEN_PARAMS)} arguments")
    given = bound_keywords(e, OPEN_PARAMS, "`open`")
    if "file" not in given:
        raise error_at(e, Code.INVALID_ARGUMENTS, "`open` is missing argument `file`")
    if "buffering" in given:
        raise error_at(given["buffering"], Code.INVALID_ARGUMENTS, "`open` does not take `buffering`", FLUSHED)
    mode, binary = open_mode(given.get("mode"), e)
    if not isinstance(given["file"], ast.JoinedStr) and base_type(cx, given["file"]) == INT:
        return open_descriptor(cx, e, given, binary)
    if binary:
        binary_arguments(given)
        updates = [] if mode in BYTES_OPENS else [open_letter(cx, given.get("mode"), None, e)]
        open_as(cx, e, [given["file"]], BYTES_OPENS.get(mode, Intrinsic.OPEN_UPDATE_BYTES), updates)
        return BFILE
    open_text(cx, e, given, mode)
    return FILE


def open_text(cx: FnCtxt, e: ast.Call, given: dict[str, ast.expr], mode: str) -> None:
    letter = open_letter(cx, given.get("mode"), given.get("newline"), e)
    errors = error_handler(given.get("errors"))
    file, encoding, handler = given["file"], given.get("encoding"), constants_at([errors], e)
    if encoding is not None and not isinstance(encoding, ast.Constant):
        open_encoded(cx, e, [file, encoding, letter, *handler])
        return
    codec = codec_number(None if encoding is None or is_none(encoding) else encoding)
    if codec:
        open_as(cx, e, [file], Intrinsic.OPEN_CODED, [*constants_at([codec], e), letter, *handler])
    elif mode in OPENS and int_literal(letter) == ord(mode) and (mode != "r" or not errors):
        open_as(cx, e, [file], OPENS[mode], [])
    else:
        open_as(cx, e, [file], Intrinsic.OPEN_DECODING, [letter, *handler])


def open_encoded(cx: FnCtxt, e: ast.Call, given: list[ast.expr]) -> None:
    cx.arguments[e] = given
    read_as_base(cx, given[:2])
    for i in range(len(given)):
        if i == 1:
            read_or_default(cx, given, i, "utf-8", "`open`")
        else:
            typed_nth(cx, given, i, (INT if i else STR, Mode.READ), "`open`")
    cx.calls[e] = Intrinsic.OPEN_ENCODED


def open_letter(cx: FnCtxt, mode: ast.expr | None, newline: ast.expr | None, e: ast.Call) -> ast.expr:
    if not isinstance(mode, ast.IfExp):
        return mode_letter(open_mode(mode, e)[0], newline, e)
    again = None if newline is None else cx.bindings.copied(newline)
    body, orelse = open_letter(cx, mode.body, newline, e), open_letter(cx, mode.orelse, again, e)
    return placed(ast.IfExp(mode.test, body, orelse), mode)


def mode_letter(mode: str, newline: ast.expr | None, e: ast.Call) -> ast.expr:
    if isinstance(newline, ast.IfExp):
        body, orelse = mode_letter(mode, newline.body, e), mode_letter(mode, newline.orelse, e)
        return placed(ast.IfExp(newline.test, body, orelse), newline)
    shift = newline_shift(newline)
    return constants_at([ord(mode) - (0 if mode in WRITES else shift)], e)[0]


def open_descriptor(cx: FnCtxt, e: ast.Call, given: dict[str, ast.expr], binary: bool) -> Type:
    if binary:
        binary_arguments(given)
    encoding, errors = given.get("encoding"), error_handler(given.get("errors"))
    if errors or (encoding is not None and not is_none(encoding) and codec_number(encoding)):
        message = "a file made from a descriptor reads and writes UTF-8 and takes no `errors`"
        raise error_at(e, Code.INVALID_ARGUMENTS, message, help_only("open the file by its path"))
    letter = open_letter(cx, given.get("mode"), given.get("newline"), e)
    cx.arguments[e] = [given["file"], letter, *constants_at([binary], e)]
    typed_arguments(cx, e, [(t, Mode.READ) for t in (INT, INT, BOOL)], "`open`")
    cx.calls[e] = Intrinsic.OPEN_DESCRIPTOR
    return BFILE if binary else FILE


def open_as(cx: FnCtxt, e: ast.Call, texts: list[ast.expr], how: Intrinsic, options: list[ast.expr]) -> None:
    cx.arguments[e] = [*texts, *options]
    read_as_base(cx, texts)
    typed_arguments(cx, e, [*[(STR, Mode.READ)] * len(texts), *[(INT, Mode.READ)] * len(options)], "`open`")
    cx.calls[e] = how


def error_handler(errors: ast.expr | None) -> int:
    return handler_number(None if errors is None or is_none(errors) else errors)


def newline_shift(newline: ast.expr | None) -> int:
    if newline is None or (isinstance(newline, ast.Constant) and newline.value is None):
        return 0
    text = newline.value if isinstance(newline, ast.Constant) else None
    if not isinstance(text, str) or text not in NEWLINE_SHIFTS:
        raise error_at(
            newline,
            Code.INVALID_ARGUMENTS,
            '`open` takes `newline=""` or `newline="\\n"`, which read and write the text as it is',
            help_only("leave `newline` out to read `\\r\\n` and `\\r` as `\\n`"),
        )
    return NEWLINE_SHIFTS[text]


def open_mode(mode: ast.expr | None, e: ast.Call) -> tuple[str, bool]:
    if mode is None:
        return "r", False
    if isinstance(mode, ast.IfExp):
        binary = open_mode(mode.body, e)[1]
        if binary != open_mode(mode.orelse, e)[1]:
            raise error_at(mode, Code.INVALID_ARGUMENT_TYPE, TWO_KINDS, help_only("write one `open` for each of them"))
        return CHOSEN, binary
    text = mode.value if isinstance(mode, ast.Constant) else None
    if not isinstance(text, str):
        raise error_at(mode, Code.INVALID_ARGUMENT_TYPE, UNKNOWN_MODE, WRITTEN_MODE)
    kinds, binary, updates = [c for c in text if c in OPENS], "b" in text, "+" in text
    both = binary and "t" in text
    if both or len(kinds) != 1 or sorted(text) != sorted({*text} & {*kinds, "b", "t", "+"}):
        reason = "a file is text or binary, not both" if both else "unknown mode"
        raise error_at(mode, Code.INVALID_ARGUMENT_TYPE, f"`{text}` is not a mode of `open`: {reason}")
    return UPDATES[kinds[0]] if updates else kinds[0], binary


def input_line(cx: FnCtxt, e: ast.Call) -> Type:
    if e.keywords or len(e.args) > 1:
        raise error_at(e, Code.INVALID_ARGUMENTS, "`input` takes an optional prompt")
    if not cx.module.executable:
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"`input` is not available: {OWNED_BY_PYTHON}")
    prompt = e.args[0] if e.args else placed(ast.Constant(""), e)
    cx.arguments[e] = [prompt]
    typed_arguments(cx, e, [(STR, Mode.READ)], "`input`")
    cx.calls[e] = Intrinsic.INPUT
    return STR


def std_stream(cx: FnCtxt, e: ast.Call) -> Type:
    stream = e.args[0].value if isinstance(e.args[0], ast.Constant) else 1
    if stream not in OWN_STREAMS and not cx.module.executable:
        out = "the `buffer` of a stream is out" if reads_bytes(e) else "`sys.stdin` and `sys.stderr` are out"
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"{out}: {OWNED_BY_PYTHON}")
    typed_arguments(cx, e, [(INT, Mode.READ)], "`sys` stream")
    cx.calls[e] = Intrinsic.STD_STREAM
    return BFILE if reads_bytes(e) else FILE


def file_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
    return file_call(cx, e, f, name, TEXT_FILE)


def bfile_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
    return file_call(cx, e, f, name, BYTES_FILE)


def file_call(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str, kind: tuple[Type, Methods, Methods]) -> Type:
    file, methods, with_argument = kind
    if name not in methods:
        names = ", ".join(m for m in methods if not m.startswith("$"))
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"a file has no method `{name}`", help_only(f"use {names}"))
    if e.keywords:
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes no keyword arguments")
    if isinstance(f.value, ast.Call):
        cx.temporaries.add(f.value)
    if name in ASKED:
        receive(cx, f.value, file, Mode.READ)
    else:
        changed_in_place(cx, f.value, file)
    more = name in with_argument and len(e.args) > len(methods[name][0])
    params, ret, cx.calls[e] = with_argument[name] if more else methods[name]
    if len(e.args) == 1 and (name == "read" or (name == "readline" and file == BFILE)):
        given = cx.arguments[e] = list(e.args)
        read_or_default(cx, given, 0, -1, f"`{name}`")
        return ret
    return read_args(cx, e, name, (params, ret))
