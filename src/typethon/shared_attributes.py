import ast
import copy

from typethon.astutil import definition_names, is_docstring, named, own_nodes, placed, read_names
from typethon.class_shape import attribute_wrapper, attributes_of, based_on
from typethon.codes import Code
from typethon.errors import CompileError, Diagnostics, error_at, help_only
from typethon.nested_classes import hoist_nested_classes

Shared = dict[tuple[str, str], str]
Function = ast.FunctionDef | ast.AsyncFunctionDef
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def changeable_attributes(tree: ast.Module) -> dict[str, dict[str, ast.stmt]]:
    found: dict[str, dict[str, ast.stmt]] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            found[node.name] = {
                name: item
                for _, item, name, _ in attributes_of(node)
                if not (isinstance(item, ast.AnnAssign) and attribute_wrapper(item.annotation) == "Final")
            }
    return found


def receivers(tree: ast.Module) -> dict[int, tuple[str, str]]:
    found: dict[int, tuple[str, str]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for item in node.body:
            if (
                isinstance(item, FUNCTIONS)
                and item.args.args
                and any(named(d, ("classmethod",)) for d in item.decorator_list)
            ):
                found[id(item)] = (item.args.args[0].arg, node.name)
    return found


def has_subclass(tree: ast.Module, name: str) -> bool:
    return any(isinstance(n, ast.ClassDef) and based_on(n, name) for n in ast.walk(tree))


def assigned_through(
    scope: ast.AST, receiver: tuple[str, str] | None, classes: dict[str, dict[str, ast.stmt]]
) -> list[tuple[ast.Attribute, str, bool]]:
    found: list[tuple[ast.Attribute, str, bool]] = []
    for n in own_nodes(scope):
        if not (isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name)):
            continue
        by_receiver = receiver is not None and n.value.id == receiver[0]
        owner = receiver[1] if by_receiver and receiver is not None else n.value.id
        if n.attr in classes.get(owner, {}):
            found.append((n, owner, by_receiver))
    return found


def unique_name(owner: str, attr: str, taken: set[str]) -> str:
    name = f"{owner}__{attr}"
    while name in taken:
        name += "_"
    taken.add(name)
    return name


class Reassigned(ast.NodeTransformer):
    def __init__(self, names: dict[int, str]) -> None:
        self.names = names

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        name = self.names.get(id(node))
        if name is None:
            self.generic_visit(node)
            return node
        return placed(ast.Name(name, ast.Store()), node)


def declared_value(item: ast.stmt, var: str, at: ast.AST) -> ast.stmt:
    target = placed(ast.Name(var, ast.Store()), at)
    assert isinstance(item, ast.Assign | ast.AnnAssign)
    value = copy.deepcopy(item.value)
    assert value is not None
    if isinstance(item, ast.AnnAssign) and isinstance(item.annotation, ast.Subscript):
        return placed(ast.AnnAssign(target, copy.deepcopy(item.annotation.slice), value, 1), at)
    return placed(ast.Assign([target], value), at)


def reject_receiver(node: ast.Attribute, owner: str, receiver: tuple[str, str] | None) -> CompileError:
    return error_at(
        node,
        Code.INVALID_ASSIGNMENT,
        f"`{node.attr}` is assigned through `{receiver[0] if receiver else 'cls'}`, which is the subclass "
        f"it was called on, and CPython then gives that subclass an attribute of its own",
        help_only(f"assign `{owner}.{node.attr}`"),
    )


def insert_globals(tree: ast.Module, declared: dict[int, list[str]]) -> None:
    for scope in ast.walk(tree):
        if isinstance(scope, FUNCTIONS) and id(scope) in declared:
            at = 1 if scope.body and is_docstring(scope.body[0]) else 0
            scope.body.insert(at, placed(ast.Global(declared[id(scope)]), scope.body[at]))


def insert_values(tree: ast.Module, classes: dict[str, dict[str, ast.stmt]], shared: Shared) -> None:
    body: list[ast.stmt] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            body += [declared_value(classes[o][a], v, node) for (o, a), v in shared.items() if o == node.name]
        body.append(node)
    tree.body = body


def share_assigned_attributes(tree: ast.Module) -> Shared:
    classes = changeable_attributes(tree)
    if not any(classes.values()):
        return {}
    taken = read_names(tree) | definition_names(ast.walk(tree))
    owners = receivers(tree)
    scopes = [(tree, None), *((f, owners.get(id(f))) for f in ast.walk(tree) if isinstance(f, FUNCTIONS))]
    shared: Shared = {}
    names: dict[int, str] = {}
    declared: dict[int, list[str]] = {}
    for scope, receiver in scopes:
        for node, owner, by_receiver in assigned_through(scope, receiver, classes):
            if by_receiver and has_subclass(tree, owner):
                raise reject_receiver(node, owner, receiver)
            var = shared.setdefault((owner, node.attr), unique_name(owner, node.attr, taken))
            names[id(node)] = var
            if var not in declared.setdefault(id(scope), []):
                declared[id(scope)].append(var)
    if not shared:
        return {}
    Reassigned(names).visit(tree)
    insert_globals(tree, declared)
    insert_values(tree, classes, shared)
    return shared


def settle_classes(tree: ast.Module, errors: Diagnostics) -> Shared:
    shared: Shared = {}
    with errors.within():
        hoist_nested_classes(tree)
    with errors.within():
        shared = share_assigned_attributes(tree)
    return shared
