import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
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


EXITS = ("exit", "quit")


def undefined(node: ast.AST, name: str, code: Code, message: str) -> CompileError:
    if name in EXITS and isinstance(node, ast.Name):
        reason = f"`{name}` is put there by the `site` module for the interactive interpreter"
        fix = Fix("write `sys.exit`", Applicability.SAFE, (replaced(node, "sys.exit"),), (("sys", ""),))
        return error_at(node, code, reason, fix)
    if name in REFUSED_BUILTINS:
        reason, advice = REFUSED_BUILTINS[name]
        return error_at(node, Code.UNSUPPORTED_SYNTAX, reason, help_only(advice))
    return error_at(node, code, message)
