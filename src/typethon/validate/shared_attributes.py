import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.syntax.astutil import placed
from typethon.syntax.declarations import decorated_by, definition_names
from typethon.syntax.expressions import is_none, named
from typethon.syntax.names import read_names, untaken
from typethon.syntax.new_nodes import declaring, loaded
from typethon.syntax.statements import assigned_value, is_docstring
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import Transformer, copied, own_nodes, walk
from typethon.validate.class_defaults import (
    read_values_as_constants,
    reject_class_defaults,
    reject_declared_defaults,
)
from typethon.validate.class_shape import (
    attribute_wrapper,
    attributes_of,
    based_on,
    class_bases,
    is_enum,
    is_record,
    names_dataclass,
)
from typethon.validate.method_aliases import write_method_aliases
from typethon.validate.nested_classes import hoist_nested_classes

Shared = dict[tuple[str, str], str]
Bases = dict[str, list[str]]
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
    for node in walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for item in node.body:
            if isinstance(item, FUNCTIONS) and item.args.args and decorated_by(item, "classmethod"):
                found[id(item)] = (item.args.args[0].arg, node.name)
    return found


def has_subclass(tree: ast.Module, name: str) -> bool:
    return any(isinstance(n, ast.ClassDef) and based_on(n, name) for n in walk(tree))


def defining_class(name: str, attr: str, classes: dict[str, dict[str, ast.stmt]], bases: Bases) -> str | None:
    work = [name]
    for cls in work:
        if attr in classes.get(cls, {}):
            return cls
        work += [base for base in bases.get(cls, []) if base not in work]
    return None


def assigned_through(
    scope: ast.AST, receiver: tuple[str, str] | None, classes: dict[str, dict[str, ast.stmt]], bases: Bases
) -> list[tuple[ast.Attribute, str, bool]]:
    found: list[tuple[ast.Attribute, str, bool]] = []
    for n in own_nodes(scope):
        if not (isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name)):
            continue
        by_receiver = receiver is not None and n.value.id == receiver[0]
        given = receiver[1] if by_receiver and receiver is not None else n.value.id
        owner = defining_class(given, n.attr, classes, bases)
        if owner is not None:
            found.append((n, owner, by_receiver))
    return found


class Reassigned(Transformer):
    def __init__(self, names: dict[int, str]) -> None:
        self.names = names

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        name = self.names.get(id(node))
        if name is None:
            self.generic_visit(node)
            return node
        return placed(ast.Name(name, ast.Store()), node)


COMPUTED = (
    ast.Call,
    ast.List,
    ast.Dict,
    ast.Set,
    ast.ListComp,
    ast.DictComp,
    ast.SetComp,
    ast.Subscript,
)


def computes(value: ast.expr) -> bool:
    if isinstance(value, ast.Call) and named(value.func, ("frozenset", "auto", "field")):
        return False
    return isinstance(value, COMPUTED) or any(isinstance(part, COMPUTED) for part in walk(value))


def plain_class(node: ast.ClassDef) -> bool:
    kept = all(isinstance(b, ast.Name) for b in node.bases) and not node.keywords
    return kept and all(map(names_dataclass, node.decorator_list)) and not is_enum(node)


def holds_none(value: ast.expr | None) -> bool:
    return isinstance(value, ast.Constant | ast.Tuple) and any(map(is_none, walk(value)))


def takes_none(node: ast.ClassDef) -> bool:
    return not (is_enum(node) or is_record(node) or based_on(node, "Protocol"))


def computed_attributes(tree: ast.Module, classes: dict[str, dict[str, ast.stmt]]) -> list[tuple[str, str]]:
    held = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    built = [(node.name, name) for node in held if plain_class(node) for name in computed_names(classes[node.name])]
    items = [(node.name, name, item) for node in held if takes_none(node) for name, item in classes[node.name].items()]
    return [*built, *((owner, name) for owner, name, item in items if holds_none(assigned_value(item)))]


def computed_names(items: dict[str, ast.stmt]) -> list[str]:
    found: list[str] = []
    for name, item in items.items():
        value = assigned_value(item)
        if value is not None and (computes(value) or any(named(part, found) for part in walk(value))):
            found.append(name)
    return found


def declared_value(item: ast.stmt, var: str, value: ast.expr, at: ast.AST) -> ast.stmt:
    wrapped = item.annotation if isinstance(item, ast.AnnAssign) else None
    made = declaring(var, wrapped.slice if isinstance(wrapped, ast.Subscript) else None, value, at)
    if isinstance(made, ast.Assign) and isinstance(item, ast.Assign):
        placed(made.targets[0], item.targets[0])
    return made


def reject_receiver(node: ast.Attribute, owner: str, receiver: tuple[str, str] | None) -> CompileError:
    return error_at(
        node,
        Code.INVALID_ASSIGNMENT,
        f"`{node.attr}` is assigned through `{receiver[0] if receiver else 'cls'}`, which is the subclass "
        f"it was called on, and CPython then gives that subclass an attribute of its own",
        help_only(f"assign `{owner}.{node.attr}`"),
    )


def refused_store(
    tree: ast.Module, node: ast.Attribute, owner: str, receiver: tuple[str, str] | None
) -> CompileError | None:
    assert isinstance(node.value, ast.Name)
    given = node.value.id if receiver is None else receiver[1]
    if given != owner:
        return error_at(
            node,
            Code.INVALID_ASSIGNMENT,
            f"`{node.attr}` is an attribute of `{owner}`, and CPython gives `{given}` one of its own here",
            help_only(f"assign `{owner}.{node.attr}`, or define `{node.attr}` in the body of `{given}` too"),
        )
    return reject_receiver(node, owner, receiver) if receiver is not None and has_subclass(tree, owner) else None


def insert_globals(tree: ast.Module, declared: dict[int, list[str]]) -> None:
    for scope in walk(tree):
        if isinstance(scope, FUNCTIONS) and id(scope) in declared:
            at = 1 if scope.body and is_docstring(scope.body[0]) else 0
            scope.body.insert(at, placed(ast.Global(declared[id(scope)]), scope.body[at]))


def class_values(owner: str, items: dict[str, ast.stmt], shared: Shared) -> list[ast.stmt]:
    known: dict[str, ast.expr] = {}
    made: list[ast.stmt] = []
    for name, item in items.items():
        var, value = shared.get((owner, name)), assigned_value(item)
        assert value is not None
        given = Replaced(known).visit(copied(value))
        if var is not None:
            made.append(declared_value(item, var, given, item))
        known[name] = given if var is None else loaded(var, item)
    return made


def insert_values(tree: ast.Module, classes: dict[str, dict[str, ast.stmt]], shared: Shared) -> None:
    body: list[ast.stmt] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            body += class_values(node.name, classes[node.name], shared)
        body.append(node)
    tree.body = body


def share_assigned_attributes(tree: ast.Module, errors: Diagnostics) -> Shared:
    classes = changeable_attributes(tree)
    if not any(classes.values()):
        return {}
    taken = read_names(tree) | definition_names(walk(tree))
    owners, bases = receivers(tree), {n.name: class_bases(n) for n in tree.body if isinstance(n, ast.ClassDef)}
    scopes = [(tree, None), *((f, owners.get(id(f))) for f in walk(tree) if isinstance(f, FUNCTIONS))]
    shared: Shared = {}
    names: dict[int, str] = {}
    declared: dict[int, list[str]] = {}
    for scope, receiver in scopes:
        for node, owner, by_receiver in assigned_through(scope, receiver, classes, bases):
            refused = refused_store(tree, node, owner, receiver if by_receiver else None)
            if refused is not None:
                errors.record(refused)
            var = shared.setdefault((owner, node.attr), untaken(f"{owner}__{node.attr}", taken))
            names[id(node)] = var
            if var not in declared.setdefault(id(scope), []):
                declared[id(scope)].append(var)
    for owner, attr in computed_attributes(tree, classes):
        shared.setdefault((owner, attr), untaken(f"{owner}__{attr}", taken))
    if not shared:
        return {}
    Reassigned(names).visit(tree)
    insert_globals(tree, declared)
    insert_values(tree, classes, shared)
    return shared


def settle_classes(tree: ast.Module, errors: Diagnostics) -> Shared:
    hoist_nested_classes(tree, errors)
    write_method_aliases(tree)
    reject_class_defaults(tree, errors)
    reject_declared_defaults(tree, errors)
    read_values_as_constants(tree)
    shared = share_assigned_attributes(tree, errors)
    errors.shown |= {name: f"{owner}.{attr}" for (owner, attr), name in shared.items()}
    return shared
