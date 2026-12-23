import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.program import Intrinsic
from typethon.middle.types import BFILE, BOOL, BYTES, FILE, INT, NONE, STR, ListT, Mode, Type
from typethon.syntax.astutil import constants_at, is_none, placed
from typethon.typeck.byte_methods import ByteMethods, handler_number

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
OPEN_PARAMS = ["file", "mode", "buffering", "encoding", "errors", "newline"]
FLUSHED = help_only("leave it out, and call `f.flush()` where the text must reach the file")
RAW_NEWLINES = ("", "\n")
UTF8 = ("utf-8", "utf8", "u8", "utf", "utf_8")
BUFFERS = (3, 4, 5)
SPECIAL_CALLS = ("open", "input", "$std_stream", "$throw")
Methods = dict[str, tuple[list[Type], Type, Intrinsic]]
MOVES: Methods = {
    "seek": ([INT], INT, Intrinsic.FILE_SEEK),
    "tell": ([], INT, Intrinsic.FILE_TELL),
    "truncate": ([], INT, Intrinsic.FILE_TRUNCATE),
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
BYTES_FILE_WITH_ARGUMENT: Methods = {**MOVES_WITH_ARGUMENT, "read": ([INT], BYTES, Intrinsic.FILE_READ_SOME)}
TEXT_FILE = (FILE, FILE_METHODS, MOVES_WITH_ARGUMENT)
BYTES_FILE = (BFILE, BYTES_FILE_METHODS, BYTES_FILE_WITH_ARGUMENT)
FILE_ONLY = "a file stays in the variable `open(...)` or `with` stored it in, where its methods are called"
OWNED_BY_PYTHON = "an extension module does not own the stdin and stderr of the process, Python does"


class Files(ByteMethods):
    def binary_arguments(self, given: dict[str, ast.expr]) -> None:
        for name in ("encoding", "errors", "newline"):
            if name in given:
                raise error_at(
                    given[name],
                    Code.INVALID_ARGUMENTS,
                    f"a binary file takes no `{name}`, as CPython's `open` raises `ValueError` for it",
                    help_only(f"leave `{name}` out, or open the file as text"),
                )

    def special_call(self, e: ast.Call, name: str) -> Type:
        if name == "open":
            return self.open_file(e)
        if name == "input":
            return self.input_line(e)
        if name == "$throw":
            return self.throw_item(e)
        return self.std_stream(e)

    def open_file(self, e: ast.Call) -> Type:
        if len(e.args) > len(OPEN_PARAMS):
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`open` takes at most {len(OPEN_PARAMS)} arguments")
        given = self.keyword_values(e, OPEN_PARAMS, "`open`")
        if "file" not in given:
            raise error_at(e, Code.INVALID_ARGUMENTS, "`open` is missing argument `file`")
        if "buffering" in given:
            raise error_at(given["buffering"], Code.INVALID_ARGUMENTS, "`open` does not take `buffering`", FLUSHED)
        mode, binary = self.open_mode(given.get("mode"), e)
        if binary:
            self.binary_arguments(given)
            self.open_as(e, given["file"], BYTES_OPENS[mode], [])
            return BFILE
        self.utf8_encoding(given.get("encoding"))
        raw, errors = self.raw_newlines(given.get("newline")), self.error_handler(given.get("errors"))
        if errors and mode == "r":
            self.open_as(e, given["file"], Intrinsic.OPEN_DECODING, [raw, errors])
        else:
            self.open_as(e, given["file"], Intrinsic.OPEN_READ_RAW if raw and mode == "r" else OPENS[mode], [])
        return FILE

    def open_as(self, e: ast.Call, file: ast.expr, how: Intrinsic, options: list[bool | int]) -> None:
        self.arguments[e] = [file, *constants_at(options, e)]
        kinds = [BOOL if isinstance(value, bool) else INT for value in options]
        self.args(e, [(t, Mode.READ) for t in (STR, *kinds)], "`open`")
        self.calls[e] = how

    def error_handler(self, errors: ast.expr | None) -> int:
        return handler_number(None if errors is None or is_none(errors) else errors)

    def raw_newlines(self, newline: ast.expr | None) -> bool:
        if newline is None or (isinstance(newline, ast.Constant) and newline.value is None):
            return False
        text = newline.value if isinstance(newline, ast.Constant) else None
        if not isinstance(text, str) or text not in RAW_NEWLINES:
            raise error_at(
                newline,
                Code.INVALID_ARGUMENTS,
                '`open` takes `newline=""` or `newline="\\n"`, which read and write the text as it is',
                help_only("leave `newline` out to read `\\r\\n` and `\\r` as `\\n`"),
            )
        return True

    def utf8_encoding(self, encoding: ast.expr | None) -> None:
        if encoding is None:
            return
        text = encoding.value if isinstance(encoding, ast.Constant) else None
        if not isinstance(text, str) or text.lower() not in UTF8:
            raise error_at(
                encoding,
                Code.INVALID_ARGUMENT_TYPE,
                "files are read and written as UTF-8",
                help_only('write `encoding="utf-8"` or leave it out'),
            )

    def open_mode(self, mode: ast.expr | None, e: ast.Call) -> tuple[str, bool]:
        if mode is None:
            return "r", False
        text = mode.value if isinstance(mode, ast.Constant) else None
        if not isinstance(text, str):
            raise error_at(mode, Code.INVALID_ARGUMENT_TYPE, "the mode of `open` is a string literal")
        binary = text.count("b") == 1
        plain = text.replace("b", "") if binary else text.removesuffix("t")
        if plain not in OPENS:
            reason = "`+` modes read and write one file, which a file here does not" if "+" in text else "unknown mode"
            if binary and "t" in text:
                reason = "a file is text or binary, not both"
            raise error_at(mode, Code.INVALID_ARGUMENT_TYPE, f"`{text}` is not a mode of `open`: {reason}")
        return plain, binary

    def input_line(self, e: ast.Call) -> Type:
        if e.keywords or len(e.args) > 1:
            raise error_at(e, Code.INVALID_ARGUMENTS, "`input` takes an optional prompt")
        if not self.module.executable:
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"`input` is not available: {OWNED_BY_PYTHON}")
        prompt = e.args[0] if e.args else placed(ast.Constant(""), e)
        self.arguments[e] = [prompt]
        self.args(e, [(STR, Mode.READ)], "`input`")
        self.calls[e] = Intrinsic.INPUT
        return STR

    def std_stream(self, e: ast.Call) -> Type:
        stream = e.args[0].value if isinstance(e.args[0], ast.Constant) else 1
        if stream != 1 and not self.module.executable:
            out = "the `buffer` of a stream is out" if stream in BUFFERS else "`sys.stdin` and `sys.stderr` are out"
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"{out}: {OWNED_BY_PYTHON}")
        self.args(e, [(INT, Mode.READ)], "`sys` stream")
        self.calls[e] = Intrinsic.STD_STREAM
        return BFILE if stream in BUFFERS else FILE

    def file_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
        return self.file_call(e, f, name, TEXT_FILE)

    def bfile_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
        return self.file_call(e, f, name, BYTES_FILE)

    def file_call(self, e: ast.Call, f: ast.Attribute, name: str, kind: tuple[Type, Methods, Methods]) -> Type:
        file, methods, with_argument = kind
        if name not in methods:
            names = ", ".join(m for m in methods if not m.startswith("$"))
            raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"a file has no method `{name}`", help_only(f"use {names}"))
        if e.keywords:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes no keyword arguments")
        self.changed_in_place(f.value, file)
        more = name in with_argument and len(e.args) > len(methods[name][0])
        params, ret, self.calls[e] = with_argument[name] if more else methods[name]
        return self.read_args(e, name, (params, ret))
