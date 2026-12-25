import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.middle.library import Forms, Library, Picked, Variant, defined_in, internal_name
from typethon.middle.types import ClassT, DynT, OptT, Type
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import bool_literal, int_literal, is_none, string_literal
from typethon.syntax.new_nodes import called

MODULE, IO = "subprocess", "io"
STREAM, STREAMS = internal_name(MODULE, "descriptor"), ("stdin", "stdout", "stderr")
FILES = {"text": ("TextIO", "TextIOWrapper"), "bytes": ("BinaryIO", "BufferedReader")}
WALKERS = ("text_lines", "byte_lines")
STARTING = ("Popen", "run", "check_output", "call", "check_call")


UNBUFFERED = "`stdin` is written in blocks; leave `bufsize` out, and call `flush()` where the program must read it"


def is_text_mode(call: ast.Call) -> bool:
    for kw in call.keywords:
        if kw.arg == "encoding" and (string_literal(kw.value) or "").lower() in ("utf-8", "utf8"):
            kw.arg, kw.value = "text", placed(ast.Constant(True), kw.value)
        if kw.arg in ("encoding", "errors"):
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, "typethon reads text as UTF-8; write `text=True`")
        if kw.arg in ("text", "universal_newlines"):
            given = bool_literal(kw.value)
            if given is not None:
                return given
            message = f"`{kw.arg}` is `True` or `False` written out, so the type of the output is known"
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, message)
    return False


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


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    overloads={
        "run": (("run_text", is_text_mode),),
        "check_output": (("check_output_text", is_text_mode),),
        "Popen": (("PopenText", is_text_mode),),
    },
    same_as={name: (IO, name) for names in FILES.values() for name in (*names, *WALKERS)},
    variants={
        STREAM: tuple(
            Variant(f"{STREAM}__{kind}", 0, "stream", Picked.TYPE, held_as(names)) for kind, names in FILES.items()
        )
    },
    forms=SubprocessForms,
)
