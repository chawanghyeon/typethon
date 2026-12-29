import ast
import collections.abc
from functools import cache

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostics,
    Fix,
    Note,
    error_at,
    help_only,
    replaced,
    span_of,
)
from typethon.expand.library_definitions import moved_into_library
from typethon.libraries.collections_abc.prelude import PRELUDE
from typethon.libraries.dataclasses.functions import decorated
from typethon.lowering.inherit import TypeArguments
from typethon.middle.function_names import PYTHON, inherited, shown_name
from typethon.middle.library import QUALIFIER, Expansion, sibling_name, sibling_of
from typethon.middle.program import DEFAULTED, UNSET, completes
from typethon.middle.special import CHANGING, EXTENDS, SPECIAL
from typethon.syntax.annotation_parts import named_base, type_arguments, type_names, unquoted
from typethon.syntax.arguments import second_of_two
from typethon.syntax.astutil import placed
from typethon.syntax.contracts import INOUT, lends_result, mode_of, take_result_contracts
from typethon.syntax.declarations import classes_by_name
from typethon.syntax.expressions import named
from typethon.syntax.imports import drop_imports, imports_in
from typethon.syntax.new_nodes import loaded, part_of, whole
from typethon.syntax.scopes import hide_locals
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import check_items, copied, walk
from typethon.validate.class_shape import changes_self, members, methods_of
from typethon.validate.imports import types_written
from typethon.validate.type_names import calls_type_var

MODULE = "collections.abc"
PAIR, ITEM = ("K", "V"), ("T",)
PARAMETERS = {
    "Iterable": ITEM,
    "Iterator": ITEM,
    "Sequence": ITEM,
    "MutableSequence": ITEM,
    "Set": ITEM,
    "MutableSet": ITEM,
    "Mapping": PAIR,
    "MutableMapping": PAIR,
}
BASE_ONLY = {"MutableMapping": "dict", "MutableSequence": "list", "MutableSet": "set", "Set": "set"}
GETTER, EQUAL, SETDEFAULT = "__getitem__", "__eq__", "setdefault"
SHARED = {"int", "float", "bool", "str", "bytes", "tuple", "None"}
FROM_ITERABLE = "_from_iterable"

Methods = dict[str, ast.FunctionDef]


def hidden_name(name: str) -> str:
    stem, _, kind = name.rpartition(QUALIFIER)
    if stem and kind in (DEFAULTED, UNSET, PYTHON):
        return inherited(stem, kind)
    base, suffix = sibling_of(name)
    return sibling_name(f"self.{base}", suffix).partition(".")[2] if suffix else name


@cache
def prelude_classes() -> dict[str, ast.ClassDef]:
    tree = ast.parse(PRELUDE)
    take_result_contracts(tree)
    found = classes_by_name(tree.body)
    for method in methods_of([*found.values()]):
        method.name = hidden_name(method.name)
    return found


def provided(name: str) -> Methods:
    node = prelude_classes()[name]
    above = [provided(named_base(base) or "") for base in node.bases]
    return {**(above[0] if above else {}), **members(node)}


def inherited_methods(bases: list[ast.expr], known: dict[str, ast.ClassDef]) -> Methods:
    found: Methods = {}
    for base in reversed(bases):
        cls = known.get(named_base(base) or "")
        if cls is not None:
            found |= {**inherited_methods(cls.bases, known), **members(cls)}
    return found


def held_types(base: ast.expr) -> dict[str, ast.expr]:
    name = named_base(base) or ""
    params = PARAMETERS[name]
    if not isinstance(base, ast.Subscript):
        message = f"`{name}` as a base names the types it holds, as `{name}[{', '.join(params)}]`"
        raise error_at(base, Code.INVALID_GENERIC, message)
    return dict(zip(params, type_arguments(base, params), strict=True))


def changes_when_read(getter: ast.FunctionDef | None) -> bool:
    receiver = getter.args.args[0].annotation if getter is not None and getter.args.args else None
    return receiver is not None and mode_of(unquoted(receiver)) == INOUT


def reads_item(method: ast.FunctionDef) -> bool:
    return any(isinstance(n, ast.Subscript) and named(n.value, ("self",)) for n in walk(method))


def maker(node: ast.ClassDef, base: ast.expr) -> ast.expr:
    cls = loaded(node.name, base)
    return part_of(cls, FROM_ITERABLE, base) if FROM_ITERABLE in members(node) else cls


def type_variables(tree: ast.Module) -> set[str]:
    made = [s for s in tree.body if isinstance(s, ast.Assign) and calls_type_var(s.value)]
    return {name for s in made if (name := assigned_name(s)) is not None}


def lent_items(node: ast.ClassDef, getter: ast.FunctionDef, name: str) -> CompileError:
    return error_at(
        getter,
        Code.PINNED_ITERATOR,
        f"`{name}` gives `{node.name}` an `__iter__` that hands out each item, and `{GETTER}` only lends it",
        help_only(f"leave out `{name}`, and loop over the list the items are in"),
    )


class Completion:
    def __init__(self, tree: ast.Module, executable: bool) -> None:
        given = {i.name for i in imports_in(tree) if i.module == MODULE and not i.whole}
        self.names = given & PARAMETERS.keys()
        self.variables = type_variables(tree)
        self.executable = executable
        self.known: dict[str, ast.ClassDef] = {}
        read = any(isinstance(n, ast.Attribute) and n.attr == SETDEFAULT for n in walk(tree))
        self.unread = {SETDEFAULT} if executable and not read else set[str]()

    def visit(self, node: ast.stmt) -> None:
        if not isinstance(node, ast.ClassDef):
            return
        vars(node)[EXTENDS] = tuple(name for base in node.bases for name in self.extended(named_base(base) or ""))
        if any(named_base(base) in self.names for base in node.bases):
            self.complete(node)
        self.known[node.name] = node

    def extended(self, name: str) -> tuple[str, ...]:
        if name in self.names:
            return tuple(cls.__name__ for cls in getattr(collections.abc, name).__mro__)
        return vars(self.known[name])[EXTENDS] if name in self.known else ()

    def complete(self, node: ast.ClassDef) -> None:
        kept: list[ast.expr] = []
        collections: list[ast.expr] = []
        for base in node.bases:
            if named_base(base) in self.names:
                self.add_methods(node, base, inherited_methods(kept, self.known))
                collections.append(base)
            else:
                kept.append(base)
        marks = self.marks(kept, collections)
        for mark in marks:
            moved_into_library(mark)
        node.bases = [*kept, *marks]

    def marks(self, kept: list[ast.expr], collections: list[ast.expr]) -> list[ast.expr]:
        at = collections[0]
        listed = set[str]().union(*map(type_names, kept))
        free = [n.id for base in collections for n in walk(base) if named(n, self.variables) and n.id not in listed]
        marks: list[ast.expr] = [] if "ABC" in listed else [loaded("ABC", at)]
        if free:
            params: list[ast.expr] = [loaded(name, at) for name in dict.fromkeys(free)]
            marks.append(placed(ast.Subscript(loaded("Generic", at), whole(params, at), ast.Load()), at))
        return marks

    def chosen(self, name: str, getter: ast.FunctionDef | None) -> Methods:
        found = provided(name)
        others = ["Lent"] if getter is not None and lends_result(getter) else []
        others += [] if self.executable else ["Listed"]
        for other in others:
            found |= {n: m for n, m in provided(other).items() if n in found}
        return found

    def outside(self, name: str, types: dict[str, ast.expr]) -> Methods:
        listed, held = f"Listed{name}", types.get("V") or types.get("T")
        copied_freely = held is not None and type_names(held) <= SHARED
        return provided(listed) if copied_freely and not self.executable and listed in prelude_classes() else {}

    def add_methods(self, node: ast.ClassDef, base: ast.expr, above: Methods) -> None:
        types, name = held_types(base), named_base(base) or ""
        types["Made"] = maker(node, base)
        taken = {**above, **members(node)}
        getter = taken.get(GETTER)
        if getter is not None and "T" in types and lends_result(getter):
            raise lent_items(node, getter, name)
        skipped = {*taken, *self.unread, *([EQUAL] if decorated(node) else [])}
        for written, method in (self.chosen(name, getter) | self.outside(name, types)).items():
            stem = shown_name(sibling_of(written)[0])
            if stem in skipped:
                continue
            made = copied(method)
            TypeArguments(types).visit(made)
            if changes_when_read(getter) and reads_item(made) and (written not in SPECIAL or written in CHANGING):
                changes_self(made)
            moved_into_library(made)
            hide_locals(made)
            completes(made, Note(span_of(base), f"`{node.name}` takes `{stem}` from `{name}`", inherited=True))
            node.body.append(made)


def builtin_instead(node: ast.Name, types: set[ast.AST]) -> Fix:
    builtin = BASE_ONLY[node.id]
    if node in types:
        return Fix(f"write `{builtin}` here", Applicability.SAFE, (replaced(node, builtin),))
    return help_only(f"name `{builtin}`, or the class of the program that extends it")


def refuse_elsewhere(tree: ast.Module, names: set[str], errors: Diagnostics) -> None:
    known, nodes = len(errors.found), list(walk(tree))
    tests = [second_of_two(n) for n in nodes if isinstance(n, ast.Call) and named(n.func, ("isinstance",))]
    tested = {part for given in tests if given is not None for part in walk(given)}
    types = {n for note in types_written(nodes) for n in walk(note)}
    types |= {n.value for n in nodes if isinstance(n, ast.Subscript)}
    for node in nodes:
        if named(node, names) and node not in tested:
            message = f"`{node.id}` is only the base of a class"
            errors.record(error_at(node, Code.INVALID_GENERIC, message, builtin_instead(node, types)))
    errors.settle_after(known, tree)


def complete_classes(tree: ast.Module, given: Expansion) -> None:
    work = Completion(tree, given.executable)
    if not work.names:
        return
    check_items(tree, work.visit, given.errors)
    refuse_elsewhere(tree, work.names & {*BASE_ONLY}, given.errors)
    drop_imports(tree, lambda i: i.absolute and i.module == MODULE and i.name in BASE_ONLY)
