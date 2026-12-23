import ast
from collections.abc import Callable

from typethon.diagnostics.errors import WALKING
from typethon.syntax.astutil import (
    access_path,
    assigned_target,
    assigning,
    called_method,
    is_docstring,
    is_moded,
    loaded,
    named,
    names_of,
)
from typethon.syntax.walk import walk

RECEIVERS = ("self", "cls")
ALIAS = "alias"


def borrowed_parameter(arg: ast.arg) -> bool:
    ann = arg.annotation
    if ann is None or arg.arg in RECEIVERS:
        return False
    return not is_moded(ann) or named(ann.value, ("inout",))


def walks_from(value: ast.expr, name: str) -> bool:
    return any(
        isinstance(n, ast.Attribute | ast.Subscript)
        and isinstance(root := access_path(n)[0], ast.Name)
        and root.id == name
        for n in walk(value)
    )


def walking(func: ast.FunctionDef, name: str) -> bool:
    stores = [n for n in names_of(func.body, name) if not isinstance(n.ctx, ast.Load)]
    assigns = [s for s in walk(func) if isinstance(s, ast.Assign) and named(assigned_target(s), (name,))]
    shadowed = [a for a in walk(func) if isinstance(a, ast.arg) and a.arg == name]
    return (
        bool(stores)
        and len(assigns) == len(stores)
        and len(shadowed) == 1
        and all(walks_from(s.value, name) for s in assigns)
    )


def walk_parameters(func: ast.FunctionDef, fresh: Callable[[], str]) -> None:
    args = [*func.args.args, *func.args.kwonlyargs]
    for arg in [a for a in args if borrowed_parameter(a) and walking(func, a.arg)]:
        local = f"{arg.arg}{WALKING}{fresh()}"
        for n in names_of(func.body, arg.arg):
            n.id = local
        at = func.body[0]
        given = loaded(arg.arg, at)
        held = called_method(given, ALIAS, [], at) if named(arg.annotation, ("Any",)) else given
        copy_in = assigning(local, held, at)
        func.body.insert(1 if is_docstring(at) and len(func.body) > 1 else 0, copy_in)
