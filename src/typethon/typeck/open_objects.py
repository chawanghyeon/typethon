import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.natives import PREFIX
from typethon.middle.program import Func
from typethon.middle.types import Mode, OpaqueT, Type, components
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import calls_hidden
from typethon.syntax.expressions import access_path
from typethon.syntax.statements import assigned_value
from typethon.typeck.state import FnCtxt

APART = "do this in a Python file, and take the numbers, texts, lists and dicts that it gives"
KEPT = (
    "go on in the same expression, give the result a type that typethon has, as `n: int = ...`, or do this in a "
    "Python file and take the numbers and texts from it"
)


def is_open(t: Type | None) -> bool:
    return isinstance(t, OpaqueT) and t.rules.open != ""


def holds_open(t: Type) -> bool:
    return is_open(t) or any(map(holds_open, components(t)))


def package_type(cx: FnCtxt, node: ast.expr) -> CompileError | None:
    root = access_path(node)[0]
    made = cx.module.values.get(root.id) if isinstance(root, ast.Name) else None
    if made is None or not cx.libraries.leads_outside(assigned_value(made)):
        return None
    message = f"`{source_text(node)}` is a class of a Python package, whose objects have no place in a signature"
    return error_at(node, Code.PACKAGE_OBJECT, message, help_only(APART))


def package_parameter(cx: FnCtxt, func: Func, arg: ast.arg, passed: list[Type]) -> CompileError | None:
    if not any(map(holds_open, passed)):
        return None
    message = f"parameter `{arg.arg}` of `{func.node.name}` cannot hold an object of a Python package"
    return error_at(arg, Code.PACKAGE_OBJECT, message, help_only(APART))


def refuse_open_loop(it: ast.expr, t: Type) -> None:
    if is_open(t):
        raise error_at(
            it,
            Code.PACKAGE_OBJECT,
            "a loop would give its variable an object of a Python package",
            help_only(f"loop over typed values, kept before: `items: list[TYPE] = list({source_text(it)})`"),
        )


def hidden_step(e: ast.expr) -> bool:
    return isinstance(e, ast.Call) and calls_hidden(e, PREFIX)


def refuse_kept(cx: FnCtxt, e: ast.expr, t: Type, use: Mode) -> None:
    if use is Mode.OWN and holds_open(t) and e not in cx.discarded and not hidden_step(e):
        message = "an object of a Python package cannot be kept, passed or returned"
        raise error_at(e, Code.PACKAGE_OBJECT, message, help_only(KEPT))
