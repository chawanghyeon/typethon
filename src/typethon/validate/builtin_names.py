import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Fix, error_at, help_only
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


def undefined(node: ast.AST, name: str, code: Code, message: str, fix: Fix | None = None) -> CompileError:
    if name in REFUSED_BUILTINS:
        reason, advice = REFUSED_BUILTINS[name]
        return error_at(node, Code.UNSUPPORTED_SYNTAX, reason, help_only(advice))
    return error_at(node, code, message, fix)
