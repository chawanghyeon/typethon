import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.validate.imports import REFUSED_BUILTINS

BUILTINS = {
    "len",
    "bool",
    "chr",
    "ord",
    "divmod",
    "pow",
    "round",
    "hex",
    "bin",
    "oct",
    "print",
    "str",
    "bytes",
    "repr",
    "int",
    "float",
    "abs",
    "min",
    "max",
    "range",
    "enumerate",
    "zip",
    "reversed",
    "sorted",
    "sum",
    "any",
    "all",
    "isinstance",
    "callable",
    "next",
    "anext",
    "open",
    "input",
    "hash",
    "format",
    "ascii",
}
BYTEARRAY = "`bytearray` is not supported: a buffer that changes in place would share its storage with every view of it"


def undefined(node: ast.AST, name: str, code: Code, message: str) -> CompileError:
    if name == "bytearray":
        advice = "change a `list[int]` and call `bytes(items)`, or build a new `bytes`"
        return error_at(node, Code.UNSUPPORTED_SYNTAX, BYTEARRAY, help_only(advice))
    if name in REFUSED_BUILTINS:
        reason, advice = REFUSED_BUILTINS[name]
        return error_at(node, Code.UNSUPPORTED_SYNTAX, reason, help_only(advice))
    return error_at(node, code, message)
