import ast
from collections.abc import Container, Mapping

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.middle.function_names import INIT
from typethon.syntax.annotation_parts import annotation_members, named_base, unquoted
from typethon.syntax.astutil import in_library, placed, stands_for, write_as
from typethon.syntax.contracts import CONTRACTS, contract_named
from typethon.syntax.declarations import functions_in
from typethon.syntax.expressions import named
from typethon.syntax.names import attributes_in, is_dunder, names_within, plain_names
from typethon.syntax.scopes import bound_in, names_module
from typethon.syntax.statements import assigned_name, assigned_value, lent, paired, stored_places
from typethon.syntax.walk import copied, walk
from typethon.validate.class_shape import Constant, constant, methods_of, type_annotations

Definition = ast.FunctionDef | ast.ClassDef


def builds_at_start(value: ast.expr, plain: tuple[type, ...], values: Container[str]) -> bool:
    return any(not isinstance(part, plain) or named(part, values) for part in walk(value))


SHOWN_BY = ("__repr__", "__str__", "__format__")
SHOWING = frozenset({"print", "str", "repr", "format", "ascii", "format_map"})
LITERAL_PARTS = (ast.Constant, ast.UnaryOp, ast.BinOp, ast.Tuple, ast.Load)


def folded(e: ast.expr) -> bool:
    return all(isinstance(n, (*LITERAL_PARTS, ast.unaryop, ast.operator)) for n in walk(e))


def built_names(node: ast.AST) -> list[str]:
    if not isinstance(node, ast.Assign):
        named = constant(node)
        return [] if named is None else [named[0]]
    places = stored_places(node.targets)
    names = plain_names(places)
    return names if len(names) == len(places) else []


def each_target(node: ast.Assign, tree: ast.Module) -> list[tuple[ast.expr, ast.expr]] | None:
    target, value = node.targets[0], node.value
    if len(node.targets) > 1:
        return [(t, copied(value)) for t in node.targets] if folded(value) else None
    pairs = paired(target, value)
    return pairs if pairs and reached_names(value, Receivers(tree)).isdisjoint(built_names(node)) else None


def assigned_alone(target: ast.expr, value: ast.expr, node: ast.stmt) -> ast.Assign:
    made = placed(ast.Assign([target], value), node)
    write_as(made, stands_for(node))
    return made


def separated(node: ast.stmt, tree: ast.Module) -> list[ast.stmt]:
    parts = each_target(node, tree) if isinstance(node, ast.Assign) and built_names(node) else None
    if parts is None:
        return [node]
    return [step for target, value in parts for step in separated(assigned_alone(target, value, node), tree)]


def separate_targets(tree: ast.Module) -> None:
    tree.body = [step for node in tree.body for step in separated(node, tree)]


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
        node = assigned_alone(node.target, value.value, node)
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
        names = [node.name] if isinstance(node, ast.FunctionDef | ast.ClassDef) else built_names(node)
        found |= dict.fromkeys(names, position)
    return found


def is_special(node: ast.AST) -> bool:
    return isinstance(node, ast.FunctionDef) and is_dunder(node.name)


def run_by(node: ast.AST, shown: bool = True) -> list[ast.AST]:
    if not isinstance(node, ast.ClassDef):
        return [node]
    items = [item for item in node.body if not isinstance(item, ast.FunctionDef) or is_special(item)]
    return [*node.bases, *(item for item in items if shown or not is_shown_by(item))]


def read_beside_types(node: ast.AST) -> list[ast.Name]:
    notes = {id(n) for note in type_annotations(node) for n in walk(note)}
    return [n for n in names_within(node) if isinstance(n.ctx, ast.Load) and id(n) not in notes]


def free_reads(node: ast.AST) -> set[str]:
    stored, given = bound_in(node)
    return {n.id for n in read_beside_types(node) if not names_module(n)} - stored - given


def held_names(value: ast.expr) -> set[ast.Name]:
    if isinstance(value, ast.Dict | ast.List | ast.Tuple):
        parts = value.values if isinstance(value, ast.Dict) else value.elts
        return set().union(*map(held_names, parts))
    return {value} if isinstance(value, ast.Name) else set()


def names_held(node: ast.AST) -> set[ast.Name]:
    value = assigned_value(node) if built_names(node) else None
    return set() if value is None else held_names(value)


def reads_of(node: ast.AST, shown: bool = True) -> set[str]:
    return set().union(*map(free_reads, run_by(node, shown)))


def shown_in(node: ast.AST) -> bool:
    called = any(n.id in SHOWING for n in read_beside_types(node)) or not SHOWING.isdisjoint(attributes_in(node))
    return called or any(isinstance(n, ast.JoinedStr | ast.Mod) for n in walk(node))


def is_shown_by(node: ast.AST) -> bool:
    return isinstance(node, ast.FunctionDef) and node.name in SHOWN_BY


def named_in(bases: list[ast.expr], name: str) -> bool:
    return any(isinstance(n, ast.Name) and n.id == name for base in bases for n in walk(base))


def family_of(cls: ast.ClassDef, classes: list[ast.ClassDef]) -> list[ast.ClassDef]:
    family, pending = [cls], [cls]
    while pending:
        c = pending.pop()
        near = [n for n in classes if named_in(c.bases, n.name) or named_in(n.bases, c.name)]
        fresh = [n for n in near if n not in family]
        family += fresh
        pending += fresh
    return family


def called_type(value: ast.expr | None, defined: Mapping[str, Definition]) -> ast.expr | None:
    if not (isinstance(value, ast.Call) and isinstance(value.func, ast.Name)):
        return None
    made = defined.get(value.func.id)
    return made.returns if isinstance(made, ast.FunctionDef) else value.func


def types_given(node: ast.AST, defined: Mapping[str, Definition]) -> dict[str, list[ast.expr]]:
    found: dict[str, list[ast.expr]] = {}
    for n in walk(node):
        name = n.arg if isinstance(n, ast.arg) else assigned_name(n)
        given = n.annotation if isinstance(n, ast.arg | ast.AnnAssign) else called_type(assigned_value(n), defined)
        if name is not None and given is not None:
            found.setdefault(name, []).append(given)
    return found


class Receivers:
    def __init__(self, tree: ast.Module, every: bool = False) -> None:
        self.tree, self.every = tree, every
        self.defined = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef | ast.ClassDef)}
        self.classes = [n for n in self.defined.values() if isinstance(n, ast.ClassDef)]
        self.owners = {id(m): c for c in self.classes for m in methods_of([c]) if m.args.args}
        self.families: dict[str, list[ast.ClassDef]] = {}
        self.types: dict[str, list[ast.expr]] = {}
        self.runs: dict[tuple[ast.AST, bool], tuple[set[str], list[ast.AST]]] = {}
        for node in tree.body:
            self.types |= types_given(node, self.defined) if built_names(node) else {}

    def family(self, cls: ast.ClassDef) -> list[ast.ClassDef]:
        if cls.name not in self.families:
            self.families[cls.name] = family_of(cls, self.classes)
        return self.families[cls.name]

    def classes_named(self, written: ast.expr) -> list[ast.ClassDef]:
        held = contract_named(unquoted(written), CONTRACTS)[1]
        names = {named_base(member) for member in annotation_members(held)}
        return [c for c in self.classes if c.name in names]

    def unknown(self, part: ast.AST) -> list[ast.ClassDef]:
        inside = in_library(part)
        return [c for c in self.classes if self.every and (not inside or c.bases or in_library(c))]

    def written(self, receiver: ast.expr, types: dict[str, list[ast.expr]]) -> list[ast.expr]:
        if isinstance(receiver, ast.Name):
            return types.get(receiver.id, [receiver])
        made = called_type(receiver, self.defined)
        return [] if made is None else [made]

    def known(self, part: ast.AST, receiver: ast.expr, types: dict[str, list[ast.expr]]) -> list[ast.ClassDef]:
        classes = [c for t in self.written(receiver, types) for c in self.classes_named(t)]
        owner = self.owners.get(id(part))
        if classes or owner is None or not isinstance(part, ast.FunctionDef):
            return classes
        above = isinstance(receiver, ast.Call) and named(receiver.func, ("super",))
        return [owner] if above or named(receiver, (part.args.args[0].arg,)) else []

    def methods(self, part: ast.AST) -> list[ast.FunctionDef]:
        bound = set[str]().union(*bound_in(part))
        types = {name: held for name, held in self.types.items() if name not in bound}
        types |= types_given(part, self.defined)
        found: list[ast.FunctionDef] = []
        for n in walk(part):
            if isinstance(n, ast.Attribute) and not isinstance(n.value, ast.Constant | ast.JoinedStr):
                known = [f for c in self.known(part, n.value, types) for f in self.family(c)]
                called = methods_of(known or self.unknown(part))
                found += [m for m in called if m.name == n.attr and not is_special(m)]
        return found


def reads_and_callees(node: ast.AST, receivers: Receivers, shown: bool) -> tuple[set[str], list[ast.AST]]:
    if (node, shown) in receivers.runs:
        return receivers.runs[node, shown]
    parts, defined, reads = run_by(node, shown), receivers.defined, reads_of(node, shown)
    named = {n.id for part in parts for n in set(names_within(part)) - names_held(node)}
    run = (named & reads) - {lent(node)}
    kept = [n for n in receivers.tree.body if run.intersection(built_names(n))]
    run |= {name.id for n in kept for name in names_held(n)}
    called = [method for part in parts for method in receivers.methods(part)]
    found = [*kept, *(defined[name] for name in run & set(defined)), *called]
    receivers.runs[node, shown] = reads, found
    return reads, found


def reached_from(start: ast.AST, receivers: Receivers, shown: bool) -> list[ast.AST]:
    pending, walked = [start], {}
    while pending:
        node = pending.pop()
        if id(node) not in walked:
            walked[id(node)] = node
            pending += reads_and_callees(node, receivers, shown)[1]
    return list(walked.values())


def reached_names(start: ast.AST, receivers: Receivers) -> set[str]:
    reached = reached_from(start, receivers, shown=False)
    shown = any(shown_in(part) for node in reached for part in run_by(node, shown=False))
    found = reached_from(start, receivers, shown=True) if shown else reached
    return set().union(*(reads_and_callees(node, receivers, shown)[0] for node in found))


def built_early(at: ast.AST, name: str, later: str) -> CompileError:
    message = f"`{later}` is defined below `{name}`, but CPython builds `{name}` when the module loads"
    return error_at(at, Code.FORWARD_REFERENCE, message, help_only(f"define `{later}` above `{name}`"))


def late_default(func: ast.FunctionDef, values: dict[str, int], position: int) -> ast.Name | None:
    defaults = [*func.args.defaults, *(d for d in func.args.kw_defaults if d is not None)]
    names = [n for d in defaults for n in walk(d) if isinstance(n, ast.Name)]
    return next((n for n in names if values.get(n.id, -1) >= position), None)


def names_defined_later(start: ast.AST, receivers: Receivers, position: int) -> list[tuple[int, str]]:
    defined = top_positions(receivers.tree)
    return sorted((defined[n], n) for n in reached_names(start, receivers) if defined.get(n, -1) >= position)


def validate_order(
    tree: ast.Module, values: dict[str, ast.stmt], setup: list[tuple[int, ast.stmt]], errors: Diagnostics
) -> None:
    defined, receivers = top_positions(tree), Receivers(tree)
    for position, node in setup:
        later = sorted(name for _, name in names_defined_later(node, receivers, position))
        built = constant(node)
        if later and built is None:
            message = f"`{later[0]}` is defined below this statement, but CPython runs it when the module loads"
            errors.record(error_at(node, Code.FORWARD_REFERENCE, message, help_only(f"define `{later[0]}` above it")))
        if later and built is not None:
            errors.record(built_early(built[1].value, built[0], later[0]))
    functions = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
    positions = {name: defined[name] for name in {*values, *functions}}
    for position, node in enumerate(tree.body):
        late = next(
            ((f, n) for f in functions_in(node) for n in [late_default(f, positions, position)] if n is not None), None
        )
        if late is not None:
            errors.record(built_early(late[1], late[0].name, late[1].id))
