import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.program import INIT
from typethon.syntax.astutil import attributes_in, functions_in, named, names_within, placed
from typethon.syntax.scopes import bound_in
from typethon.syntax.walk import walk
from typethon.validate.class_shape import Constant, constant, methods_of, type_annotations


def builds_at_start(value: ast.expr, plain: tuple[type, ...], values: Container[str]) -> bool:
    return any(not isinstance(part, plain) or named(part, values) for part in walk(value))


def declare_value(
    node: ast.stmt, name: str, value: Constant, constants: Container[str], values: dict[str, ast.stmt]
) -> None:
    if name in constants or name in values:
        raise error_at(
            node,
            Code.NAME_CONFLICT,
            f"`{name}` is already a module-level name",
            help_only("bind each module-level name once"),
        )
    if isinstance(node, ast.AnnAssign) and value.annotation is None:
        node = placed(ast.Assign(targets=[node.target], value=value.value, type_comment=None), node)
    elif isinstance(node, ast.AnnAssign) and value.annotation is not None:
        node.annotation = value.annotation
    values[name] = node


def module_value_function(statements: list[ast.stmt]) -> ast.FunctionDef:
    node = ast.parse(f"def {INIT}() -> None:\n    pass").body[0]
    assert isinstance(node, ast.FunctionDef) and node.returns is not None
    first = statements[0]
    node.body = list(statements)
    placed(node.returns, first)
    return placed(node, first)


def top_positions(tree: ast.Module) -> dict[str, int]:
    found: dict[str, int] = {}
    for position, node in enumerate(tree.body):
        named = constant(node)
        if isinstance(node, ast.FunctionDef | ast.ClassDef):
            found[node.name] = position
        elif named is not None:
            found[named[0]] = position
    return found


def free_reads(node: ast.AST) -> set[str]:
    if isinstance(node, ast.ClassDef):
        return set().union(*map(free_reads, [*node.bases, *node.body]))
    names = names_within(node)
    stored, given = bound_in(node)
    notes = {id(n) for note in type_annotations(node) for n in walk(note)}
    return {n.id for n in names if isinstance(n.ctx, ast.Load) and id(n) not in notes} - stored - given


def held_names(value: ast.expr) -> set[ast.Name]:
    if isinstance(value, ast.Dict | ast.List | ast.Tuple):
        parts = value.values if isinstance(value, ast.Dict) else value.elts
        return set().union(*map(held_names, parts))
    return {value} if isinstance(value, ast.Name) else set()


def names_held(node: ast.AST) -> set[ast.Name]:
    built = constant(node)
    return set() if built is None else held_names(built[1].value)


def callees(node: ast.AST, tree: ast.Module) -> list[ast.AST]:
    attributes = attributes_in(node)
    defined = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef | ast.ClassDef)}
    methods = methods_of([n for n in defined.values() if isinstance(n, ast.ClassDef)])
    run = free_reads(node) & {n.id for n in set(names_within(node)) - names_held(node)}
    kept = [n for n in tree.body if (built := constant(n)) is not None and built[0] in run]
    run |= {name.id for n in kept for name in names_held(n)}
    return [*(defined[name] for name in run & set(defined)), *(m for m in methods if m.name in attributes)]


def reached_names(start: ast.AST, tree: ast.Module) -> set[str]:
    names: set[str] = set()
    pending, walked = [start], set()
    while pending:
        node = pending.pop()
        if id(node) not in walked:
            walked.add(id(node))
            names |= free_reads(node)
            pending += callees(node, tree)
    return names


def built_early(at: ast.AST, name: str, later: str) -> CompileError:
    message = f"`{later}` is defined below `{name}`, but CPython builds `{name}` when the module loads"
    return error_at(at, Code.FORWARD_REFERENCE, message, help_only(f"define `{later}` above `{name}`"))


def late_default(func: ast.FunctionDef, values: dict[str, int], position: int) -> ast.Name | None:
    defaults = [*func.args.defaults, *(d for d in func.args.kw_defaults if d is not None)]
    names = [n for d in defaults for n in walk(d) if isinstance(n, ast.Name)]
    return next((n for n in names if values.get(n.id, -1) >= position), None)


def validate_order(tree: ast.Module, values: dict[str, ast.stmt], setup: list[tuple[int, ast.stmt]]) -> None:
    defined = top_positions(tree)
    for position, node in setup:
        later = sorted(n for n in reached_names(node, tree) if defined.get(n, -1) >= position)
        built = constant(node)
        if later and built is None:
            raise error_at(
                node,
                Code.FORWARD_REFERENCE,
                f"`{later[0]}` is defined below this statement, but CPython runs it when the module loads",
                help_only(f"define `{later[0]}` above it"),
            )
        if later and built is not None:
            raise built_early(built[1].value, built[0], later[0])
    positions = {name: defined[name] for name in values}
    for position, node in enumerate(tree.body):
        late = next(
            ((f, n) for f in functions_in(node) for n in [late_default(f, positions, position)] if n is not None), None
        )
        if late is not None:
            raise built_early(late[1], late[0].name, late[1].id)
