import ast
from collections.abc import Callable

from typethon.diagnostics.errors import WALKING
from typethon.syntax.annotation_parts import last_name, unannotated
from typethon.syntax.contracts import OWN, mode_of, written_contract
from typethon.syntax.expressions import access_path, named
from typethon.syntax.names import names_of
from typethon.syntax.new_nodes import assigning, called_method, loaded
from typethon.syntax.scopes import names_module
from typethon.syntax.statements import assigned_target, is_docstring
from typethon.syntax.walk import walk

RECEIVERS = ("self", "cls")
ALIAS = "alias"
WITHOUT_FIELDS = ("list", "dict", "set", "frozenset", "bytes")


def borrowed_parameter(arg: ast.arg) -> bool:
    ann = arg.annotation
    return ann is not None and arg.arg not in RECEIVERS and mode_of(ann) != OWN


def steps_of(arg: ast.arg) -> tuple[type[ast.expr], ...]:
    held = None if arg.annotation is None else unannotated(written_contract(arg.annotation)[1])
    name = last_name(held.value if isinstance(held, ast.Subscript) else held)
    return (ast.Subscript,) if name in WITHOUT_FIELDS else (ast.Attribute, ast.Subscript)


def walks_from(value: ast.expr, name: str, steps: tuple[type[ast.expr], ...]) -> bool:
    return any(
        isinstance(n, steps) and named(root := access_path(n)[0], (name,)) and not names_module(root)
        for n in walk(value)
    )


def walking(func: ast.FunctionDef, arg: ast.arg) -> bool:
    name, steps = arg.arg, steps_of(arg)
    stores = [n for n in names_of(func.body, name) if not isinstance(n.ctx, ast.Load)]
    assigns = [s for s in walk(func) if isinstance(s, ast.Assign) and named(assigned_target(s), (name,))]
    shadowed = [a for a in walk(func) if isinstance(a, ast.arg) and a.arg == name]
    return (
        bool(stores)
        and len(assigns) == len(stores)
        and len(shadowed) == 1
        and all(walks_from(s.value, name, steps) for s in assigns)
    )


def walk_parameters(func: ast.FunctionDef, fresh: Callable[[], str]) -> None:
    args = [*func.args.args, *func.args.kwonlyargs]
    for arg in [a for a in args if borrowed_parameter(a) and walking(func, a)]:
        local = f"{arg.arg}{WALKING}{fresh()}"
        for n in names_of(func.body, arg.arg):
            n.id = n.id if names_module(n) else local
        at = func.body[0]
        given = loaded(arg.arg, at)
        held = called_method(given, ALIAS, [], at) if named(arg.annotation, ("Any",)) else given
        copy_in = assigning(local, held, at)
        func.body.insert(1 if is_docstring(at) and len(func.body) > 1 else 0, copy_in)
