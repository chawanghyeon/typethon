import ast
import signal

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.middle.library import Forms, Library, Picked, Variant, defined_in, internal_name
from typethon.middle.types import BYTES, ClassT, DynT, OptT, Type
from typethon.middle.version import PYTHON
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import bool_literal, int_literal, is_none, string_literal
from typethon.syntax.new_nodes import called

MODULE, IO = "subprocess", "io"
STREAM, STREAMS = internal_name(MODULE, "descriptor"), ("stdin", "stdout", "stderr")
COMPLETED = internal_name(MODULE, "CompletedProcess")
FILES = {"text": ("TextIO", "TextIOWrapper"), "bytes": ("BinaryIO", "BufferedReader")}
WALKERS = ("text_lines", "byte_lines")
STARTING = ("Popen", "run", "check_output", "call", "check_call")


UNBUFFERED = "`stdin` is written in blocks; leave `bufsize` out, and call `flush()` where the program must read it"


TEXT_MODES = ("text", "universal_newlines")
CODED = ("encoding", "errors")
HANDLERS = ("strict", "ignore", "replace")
PIPE_ERRORS = (
    "a pipe of `Popen` is read as UTF-8 and takes no `errors`; write `errors=` in a call of `subprocess.run`, or read "
    'bytes without `text=True` and decode them with `data.decode("utf-8", "replace")`'
)
OTHER_SHELL = (
    "`executable=` runs another program than the one the first argument names; name that one first, as "
    '`["/bin/bash", "-c", command]` without `shell=True`'
)


def check_coding(kw: ast.keyword) -> None:
    text = string_literal(kw.value) or ""
    if kw.arg == "encoding" and text.lower() not in ("utf-8", "utf8"):
        raise error_at(kw.value, Code.INVALID_ARGUMENTS, "typethon reads text as UTF-8; write `text=True`")
    if kw.arg == "errors" and text not in HANDLERS:
        listed = ", ".join(f'`"{name}"`' for name in HANDLERS)
        raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"`errors` is one of {listed}, written out")


def asks_text(kw: ast.keyword) -> bool:
    given = bool_literal(kw.value)
    if given is None:
        message = f"`{kw.arg}` is `True` or `False` written out, so the type of the output is known"
        raise error_at(kw.value, Code.INVALID_ARGUMENTS, message)
    return given


def is_text_mode(call: ast.Call) -> bool:
    coded = [kw for kw in call.keywords if kw.arg in CODED and not is_none(kw.value)]
    for kw in coded:
        check_coding(kw)
    call.keywords = [kw for kw in call.keywords if kw.arg != "encoding" and (kw.arg not in CODED or kw in coded)]
    if not coded:
        return any(asks_text(kw) for kw in call.keywords if kw.arg in TEXT_MODES)
    at = coded[0].value
    text = placed(ast.keyword("text", placed(ast.Constant(True), at)), at)
    call.keywords = [*(kw for kw in call.keywords if kw.arg not in TEXT_MODES), text]
    return True


class SubprocessForms(Forms):
    def subscript(self, node: ast.Subscript, name: str) -> ast.expr | None:
        if name != "Popen" or not isinstance(node.slice, ast.Name):
            return None
        return self.program.definition(node, (MODULE, "PopenText" if node.slice.id == "str" else "Popen"))

    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name not in STARTING:
            return None
        given = {kw.arg: kw.value for kw in node.keywords}
        size = given.get("bufsize")
        if "stdin" in given and size is not None and int_literal(size) in (0, 1):
            return self.program.refused(size, UNBUFFERED)
        if "executable" in given:
            return self.program.refused(given["executable"], OTHER_SHELL)
        if name == "Popen" and "errors" in given and not is_none(given["errors"]):
            return self.program.refused(given["errors"], PIPE_ERRORS)
        for kw in node.keywords:
            if kw.arg in STREAMS and not is_none(kw.value) and self.program.target(kw.value) is None:
                kw.value = called(self.descriptor(kw.value), [kw.value], kw.value)
        return None

    def descriptor(self, value: ast.expr) -> str:
        for kind in FILES:
            self.program.definition(value, (MODULE, f"descriptor__{kind}"))
        self.program.definition(value, (MODULE, "descriptor"))
        return self.program.internal((MODULE, "descriptor"))


def held_as(names: tuple[str, ...]) -> tuple[Type, ...]:
    base, wrapper = (internal_name(IO, name) for name in names)
    found: tuple[Type, ...] = (DynT(base), ClassT(base), ClassT(wrapper))
    return (*found, *(OptT(t) for t in found))


TOO_LATE = "timestamp too large to convert to C _PyTime_t" if PYTHON < 313 else "timestamp out of range for C PyTime_t"
LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={"TOO_LATE": TOO_LATE, "SIGNALS": "\n".join(f"{s.value} {s.name}" for s in signal.Signals)},
    overloads={
        "run": (("run_text", is_text_mode),),
        "check_output": (("check_output_text", is_text_mode),),
        "Popen": (("PopenText", is_text_mode),),
    },
    same_as={name: (IO, name) for names in FILES.values() for name in (*names, *WALKERS)},
    variants={
        STREAM: tuple(
            Variant(f"{STREAM}__{kind}", 0, "stream", Picked.TYPE, held_as(names)) for kind, names in FILES.items()
        ),
        f"{COMPLETED}.$text": (Variant(f"{COMPLETED}.$text_bytes", 0, "data", Picked.TYPE, (BYTES,)),),
    },
    forms=SubprocessForms,
)
