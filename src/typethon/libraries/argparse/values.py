import argparse
import ast
import enum
import textwrap
from collections.abc import Callable, Generator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass
from types import SimpleNamespace
from typing import NoReturn, TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.libraries.argparse.run import SHOWN, TEXT, VALUE
from typethon.syntax.annotation_parts import last_name
from typethon.syntax.astutil import parsed_at, placed, source_text, tree_text
from typethon.syntax.calls import called_name, method_call
from typethon.syntax.compile_time import STRING_METHODS, evaluated, unknown_part
from typethon.syntax.contracts import mode_of
from typethon.syntax.expressions import dotted_name, impure, is_none, named, string_literal, visited
from typethon.syntax.import_forms import reads_member, reads_module
from typethon.syntax.names import loaded_names, names_within
from typethon.syntax.new_nodes import tuple_of
from typethon.syntax.scopes import bound_in, parameter_names, scope_table
from typethon.syntax.statements import assigned_name, undocumented
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import Transformer, copied, walk
from typethon.validate.class_shape import constant

CONV_STR, CONV_INT, CONV_FLOAT, CONV_PATH, CONV_FUNC = range(5)
NAMED_CONVS = {"str": CONV_STR, "int": CONV_INT, "float": CONV_FLOAT}
READERS = {
    **{f"{home}{name}.fromisoformat": f"{home}{name}" for home in ("", "datetime.") for name in ("date", "datetime")},
    "Decimal": "Decimal",
    "decimal.Decimal": "decimal.Decimal",
}
FORMATTERS = (
    "HelpFormatter",
    "RawDescriptionHelpFormatter",
    "RawTextHelpFormatter",
    "ArgumentDefaultsHelpFormatter",
    "MetavarTypeHelpFormatter",
)
LAID_OUT = "laid_out"
SIZES = {"max_help_position": "place", "width": "width"}
CONSTANTS = ("SUPPRESS", "OPTIONAL", "ZERO_OR_MORE", "ONE_OR_MORE")
Function = ast.FunctionDef | ast.AsyncFunctionDef
CALLED: dict[str, object] = {
    **{f.__name__: f for f in (str, int, float, bool, len, sorted, list, tuple, dict, range, min, max, sum)},
    **{f.__name__: f for f in (enumerate, zip, reversed, any, all, abs, round, chr, ord)},
    "$dedent": textwrap.dedent,
}
READ = (*STRING_METHODS, "format", "lstrip", "rstrip", "splitlines", "keys", "values", "items", "value", "name")
READ += ("get", "startswith", "endswith", "rsplit", "ljust", "rjust", "center")
ENUMS = {"Enum": enum.Enum, "StrEnum": enum.Enum, "IntEnum": enum.Enum, "Flag": enum.Flag, "IntFlag": enum.Flag}
CHANGES = ("append", "extend", "insert", "pop", "remove", "clear", "update", "setdefault", "sort", "reverse", "add")
ORDER_FREE = ("sorted", "len", "min", "max", "sum")


@dataclass(frozen=True)
class TypeSpec:
    conv: int
    name: str
    ann: str
    expr: str


@dataclass(frozen=True)
class FuncRef:
    name: str
    mode: str | None


@dataclass(frozen=True, eq=False)
class Written:
    source: str
    text: bool
    maybe: bool
    number: int

    def __str__(self) -> str:
        return f"{VALUE}{self.number}@@"

    def __repr__(self) -> str:
        return f"{SHOWN}{self.number}@@"

    def shown(self) -> str:
        return f"{TEXT}{self.number}@@"


class Unread:
    def __init__(self, written: object) -> None:
        self.written = written

    def refused(self, *_: object) -> NoReturn:
        raise TypeError("a part of it is known to the running program only")

    __bool__ = __str__ = __repr__ = __format__ = __eq__ = __hash__ = refused


PLAIN_SPEC = TypeSpec(CONV_STR, "str", "str", "str")
UNKNOWN_VALUE = object()


def mapped(value: object, change: Callable[[object], object]) -> object:
    if isinstance(value, dict):
        return {key: mapped(item, change) for key, item in value.items()}
    if isinstance(value, list):
        return [mapped(item, change) for item in value]
    return tuple(mapped(item, change) for item in value) if type(value) is tuple else change(value)


def guarded(value: object) -> object:
    return Unread(value) if isinstance(value, Written | CompileError) else value


def opened(value: object) -> object:
    return value.written if isinstance(value, Unread) else value


def writable(value: object) -> TypeGuard[str | int | None]:
    if isinstance(value, str):
        return value.isprintable() and not any(mark in value for mark in "\\'\"")
    return value is None or (isinstance(value, int) and value >= 0)


def fail(node: ast.AST, message: str, advice: str | None = None) -> CompileError:
    return error_at(node, Code.UNSUPPORTED_SYNTAX, message, None if advice is None else help_only(advice))


def argparse_name(name: str) -> ast.expr:
    return ast.Attribute(ast.Name("argparse", ast.Load()), name, ast.Load())


def is_argparse(e: ast.expr, name: str) -> bool:
    return reads_member(e, "argparse", name)


def given_mode(function: Function) -> str | None:
    first = function.args.args[0].annotation if function.args.args else None
    return None if first is None else mode_of(first)


def changed_place(node: ast.AST) -> ast.expr | None:
    if isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load):
        return node.value
    called = method_call(node) if isinstance(node, ast.expr) else None
    return called[1].value if called is not None and called[1].attr in CHANGES else None


def changes(node: ast.AST, name: str) -> bool:
    return name in node.names if isinstance(node, ast.Global) else named(changed_place(node), (name,))


def changed_members(tree: ast.Module) -> set[str]:
    nodes = list(walk(tree))
    stored = [n for n in nodes if isinstance(n, ast.Attribute) and not isinstance(n.ctx, ast.Load)]
    return {place.attr for place in [*stored, *map(changed_place, nodes)] if isinstance(place, ast.Attribute)}


def module_constants(tree: ast.Module) -> dict[str, ast.expr]:
    given = {found[0]: found[1].value for stmt in tree.body if (found := constant(stmt)) is not None}
    tables = [name for name, v in given.items() if isinstance(v, ast.List | ast.Dict) or set_items(v) is not None]
    changed = {name for name in tables if any(changes(node, name) for node in walk(tree))}
    return {name: value for name, value in given.items() if name not in changed}


def members_of_class(node: ast.ClassDef) -> object:
    base = next((ENUMS[n] for b in node.bases if (n := last_name(b)) in ENUMS), None)
    items = [found for stmt in node.body if (found := constant(stmt)) is not None]
    members = {name: c.value.value for name, c in items if isinstance(c.value, ast.Constant)}
    if len(members) != len(items) or not members or (base is None and node.bases):
        return None
    if base is None:
        return SimpleNamespace(**members)
    return base(node.name, members)


class Plain(Transformer):
    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        return placed(ast.Name("$dedent", ast.Load()), node) if reads_member(node, "textwrap", "dedent") else node

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        self.generic_visit(node)
        for at, (op, other) in enumerate(zip(node.ops, node.comparators, strict=True)):
            if isinstance(op, ast.In | ast.NotIn) and isinstance(other, ast.Set):
                node.comparators[at] = tuple_of(other.elts, other)
            elif isinstance(op, ast.Is | ast.IsNot) and is_none(other):
                node.ops[at] = ast.Eq() if isinstance(op, ast.Is) else ast.NotEq()
        return node


def env_name(e: ast.expr) -> bool:
    return dotted_name(e) in ("os.environ.get", "os.getenv")


def text_known(e: ast.expr) -> bool:
    if isinstance(e, ast.BoolOp):
        return all(map(text_known, e.values))
    if isinstance(e, ast.Subscript):
        return dotted_name(e.value) == "os.environ"
    if isinstance(e, ast.Call):
        return env_name(e.func) or named(e.func, ("str",))
    return isinstance(e, ast.JoinedStr) or string_literal(e) is not None


def may_be_none(e: ast.expr) -> bool:
    if isinstance(e, ast.BoolOp):
        return may_be_none(e.values[-1])
    if isinstance(e, ast.Call) and env_name(e.func):
        return len(e.args) == 1 or is_none(e.args[1])
    return is_none(e)


def unreadable(e: ast.expr) -> bool:
    parts = list(walk(e))
    return any(isinstance(n, ast.Lambda | ast.Await | ast.NamedExpr) or reads_module(n, "argparse") for n in parts)


def holds_unread(found: object) -> bool:
    if isinstance(found, dict):
        return any(map(holds_unread, found.values()))
    if isinstance(found, list | tuple):
        return any(map(holds_unread, found))
    return isinstance(found, Written | CompileError)


def holds_value(found: object) -> bool:
    if isinstance(found, list | tuple):
        return any(map(holds_value, found))
    return isinstance(found, str) and any(mark in found for mark in (VALUE, SHOWN))


def set_items(e: ast.expr) -> list[ast.expr] | None:
    if isinstance(e, ast.Set):
        return e.elts
    if not isinstance(e, ast.Call) or called_name(e) not in ("set", "frozenset") or len(e.args) != 1:
        return None
    given = e.args[0]
    return given.elts if isinstance(given, ast.List | ast.Tuple | ast.Set) else None


def free_of_order(e: ast.expr) -> set[int]:
    calls = [n for n in walk(e) if isinstance(n, ast.Call) and called_name(n) in ORDER_FREE]
    compared = [n for n in walk(e) if isinstance(n, ast.Compare)]
    return {id(a) for n in calls for a in n.args} | {id(a) for n in compared for a in n.comparators}


def known(value: object) -> object:
    if isinstance(value, CompileError):
        raise value
    return value


class Values:
    def __init__(self, tree: ast.Module, functions: dict[str, Function]) -> None:
        self.functions = functions
        self.classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
        self.constants = module_constants(tree)
        self.changed = changed_members(tree)
        self.read: set[str] = set()
        self.bound: list[dict[str, object]] = []
        self.written: dict[str, ast.expr] = {}
        self.local: set[str] = set()
        self.once: set[str] = set()
        self.reading: list[str] = []
        self.kept: list[Written] = []
        self.notes: list[ast.expr] = []
        self.noting = False

    @contextmanager
    def binding(self, values: dict[str, object]) -> Generator[None]:
        self.bound.append(values)
        try:
            yield
        finally:
            self.bound.pop()

    @contextmanager
    def inside(self, node: ast.AST, nested: bool = False) -> Generator[None]:
        before = self.local, self.written, self.bound, self.once
        own = set().union(*bound_in(node)) if isinstance(node, Function) else set()
        self.written = {name: e for name, e in self.written.items() if nested and name not in own}
        self.bound = [{n: v for n, v in values.items() if n not in own} for values in self.bound] if nested else []
        self.local, self.once = own | (self.local if nested else set()), once_stored(node)
        try:
            yield
        finally:
            self.local, self.written, self.bound, self.once = before

    def literal(self, e: ast.expr) -> object:
        if isinstance(e, ast.Constant):
            return e.value
        if isinstance(e, ast.List | ast.Tuple):
            items = [self.literal(item) for item in e.elts]
            return items if isinstance(e, ast.List) else tuple(items)
        members = set_items(e)
        if members is not None:
            return {self.literal(item) for item in members}
        for name in CONSTANTS:
            if is_argparse(e, name):
                return getattr(argparse, name)
        return self.member(e) if self.is_member(e) else self.worked_out(e)

    def is_member(self, e: ast.expr) -> TypeGuard[ast.Attribute]:
        if not isinstance(e, ast.Attribute) or not named(e.value, self.classes.keys() - self.local):
            return False
        node = self.classes[e.value.id]
        given = [found[0] for stmt in node.body if (found := constant(stmt)) is not None]
        return members_of_class(node) is None and given.count(e.attr) == 1 and e.attr not in self.changed

    def member(self, e: ast.Attribute) -> object:
        assert isinstance(e.value, ast.Name)
        given = dict(found for stmt in self.classes[e.value.id].body if (found := constant(stmt)) is not None)
        value = given[e.attr].value
        with self.inside(value), self.binding(dict.fromkeys(given, self.unwritten(e))):
            return self.table(value)

    def worked_out(self, e: ast.expr) -> object:
        e = visited(Plain(), copied(e))
        values = {name: self.named(name, e) for name in sorted(self.free_names(e) - CALLED.keys())}
        self.check_order(e, values)
        if any(isinstance(v, Written) for v in values.values()) and not isinstance(e, ast.Name):
            raise self.unwritten(e)
        members = {found[0] for made in self.classes.values() for s in made.body if (found := constant(s)) is not None}
        if unknown_part(e, {*CALLED, *values, *self.names_bound(e)}, {*READ, *members}) is not None:
            raise self.unwritten(e)
        try:
            found = evaluated(e, CALLED, {name: mapped(value, guarded) for name, value in values.items()})
            plain = isinstance(found, str | tuple | dict | set)
            found = list(found) if isinstance(found, Iterable) and not plain else found
        except Exception as err:
            raise fail(e, f"this value cannot be worked out: {type(err).__name__}: {err}") from None
        if holds_value(found):
            raise self.unwritten(e)
        return known(mapped(found, opened))

    def condition(self, e: ast.expr) -> bool:
        found = self.literal(e)
        if isinstance(found, Written):
            raise self.unwritten(e)
        return bool(found)

    def check_order(self, e: ast.expr, values: dict[str, object]) -> None:
        free = free_of_order(e)
        for node in walk(e):
            if isinstance(node, ast.Name) and isinstance(values.get(node.id), set) and id(node) not in free:
                raise self.unordered(e, node.id)

    def unordered(self, e: ast.expr, name: str) -> CompileError:
        return fail(e, f"`{name}` is a set, whose order may differ in each run", f"give it an order: `sorted({name})`")

    def ordered(self, e: ast.expr) -> object:
        found = self.literal(e)
        if isinstance(found, set):
            raise self.unordered(e, source_text(e))
        if isinstance(found, list | tuple | dict) and holds_unread(found):
            raise self.unwritten(e)
        return found

    def names_bound(self, e: ast.expr) -> set[str]:
        return {n.id for part in walk(e) if isinstance(part, ast.comprehension) for n in names_within(part.target)}

    def free_names(self, e: ast.expr) -> set[str]:
        return loaded_names(e) - self.names_bound(e)

    def named(self, name: str, at: ast.expr) -> object:
        for values in reversed(self.bound):
            if name in values:
                return known(values[name])
        members = members_of_class(self.classes[name]) if name in self.classes else None
        if members is not None:
            return members
        found = self.written.get(name) if name in self.local else self.constants.get(name)
        if name in self.reading or found is None:
            raise self.unwritten(at)
        self.reading.append(name)
        try:
            if name in self.local:
                return self.table(found)
            self.read.add(name)
            with self.inside(found):
                return self.table(found)
        finally:
            self.reading.pop()

    def keep(self, stmt: ast.stmt) -> None:
        found = self.assigned(stmt)
        if found is not None:
            self.written[found[0]] = found[1]

    def assigned(self, stmt: ast.stmt) -> tuple[str, ast.expr] | None:
        found = constant(stmt)
        if found is None or found[0] not in self.once:
            return None
        return found[0], found[1].value

    def shown(self, e: ast.expr) -> ast.expr:
        if not isinstance(e, ast.Name) or any(e.id in values for values in self.bound):
            return e
        if e.id not in self.local:
            self.read.add(e.id)
            return self.constants.get(e.id, e)
        found = self.written.get(e.id, e)
        return found if isinstance(found, ast.List | ast.Tuple) else e

    def items(self, e: ast.expr) -> list[ast.expr] | list[object]:
        shown = self.shown(e)
        if isinstance(shown, ast.List | ast.Tuple):
            return shown.elts
        pairs = method_call(shown)
        table = None if pairs is None or pairs[1].attr != "items" else pairs[1].value
        if isinstance(table, ast.Name):
            self.read.add(table.id)
            table = None if table.id in self.local else self.constants.get(table.id)
        if isinstance(table, ast.Dict):
            given = zip(table.keys, table.values, strict=True)
            return [placed(ast.Tuple([k, v], ast.Load()), v) for k, v in given if k is not None]
        found = self.literal(shown)
        if isinstance(found, set):
            raise self.unordered(shown, source_text(shown))
        if not isinstance(found, Iterable):
            raise self.unwritten(shown)
        return list(found)

    def unpacked(self, target: ast.expr, item: object) -> dict[str, object]:
        if isinstance(target, ast.Name):
            return {target.id: item}
        parts = item.elts if isinstance(item, ast.Tuple | ast.List) else item
        if not isinstance(target, ast.Tuple) or not isinstance(parts, list | tuple) or len(parts) != len(target.elts):
            raise self.unwritten(target)
        found: dict[str, object] = {}
        for part, given in zip(target.elts, parts, strict=True):
            found |= self.unpacked(part, given)
        return found

    def table(self, e: ast.expr) -> object:
        if isinstance(e, ast.List | ast.Tuple):
            items = [self.entry(item) for item in e.elts]
            return items if isinstance(e, ast.List) else tuple(items)
        if not isinstance(e, ast.Dict) or None in e.keys:
            return self.literal(e)
        return {self.literal(k): self.entry(v) for k, v in zip(e.keys, e.values, strict=True) if k is not None}

    def entry(self, e: ast.expr) -> object:
        if named(e, self.functions):
            return self.function_named(e.id)
        try:
            return self.table(e)
        except CompileError as error:
            if unreadable(e) or self.locals_read(e):
                return error
            return self.keep_source(tree_text(e), text_known(e), may_be_none(e))

    def function_named(self, name: str) -> FuncRef:
        return FuncRef(name, given_mode(self.functions[name]))

    def unwritten(self, e: ast.expr) -> CompileError:
        return fail(
            e,
            "argparse reads its options when the program is compiled, so this value must be written out",
            'use a literal such as `"text"`, `3` or `["a", "b"]`, or the name of a module constant',
        )

    def only_for_parsers(self, tree: ast.Module) -> set[str]:
        kinds = {*self.functions, *self.classes, *NAMED_CONVS, "bool"}
        given = {name: e for name, e in self.constants.items() if name in self.read and loaded_names(e) & kinds}
        free = {name for name, e in given.items() if isinstance(e, ast.Dict | ast.List | ast.Tuple) and not impure(e)}
        sources = {name for written in self.kept for name in loaded_names(ast.parse(written.source))}
        exported = [stmt for stmt in tree.body if assigned_name(stmt) == "__all__"]
        words = {n.value for stmt in exported for n in walk(stmt) if isinstance(n, ast.Constant)}
        return free - loaded_names(tree) - sources - words

    def default(self, e: ast.expr) -> object:
        try:
            return self.ordered(e)
        except CompileError:
            if unreadable(e):
                raise
            e = self.filled(e)
            local = self.locals_read(e)
            if local:
                raise fail(
                    e,
                    f"this default reads `{min(local)}`, a local variable, and argparse reads its options when the "
                    "program is compiled",
                    "leave the default out, and after `parse_args()` give the value where the field is None",
                ) from None
            return self.keep_source(tree_text(e), text_known(e), may_be_none(e))

    def locals_read(self, e: ast.expr) -> set[str]:
        local = loaded_names(e) & (self.local | set().union(*self.bound))
        marked = {name: ast.Name(f"${name}", ast.Load()) for name in local}
        read = loaded_names(visited(Replaced(marked), copied(e))) if local else set()
        return {name for name in local if f"${name}" in read}

    def filled(self, e: ast.expr) -> ast.expr:
        held = {name: self.held(name, e) for name in self.locals_read(e)}
        known = {name: ast.Constant(value) for name, value in held.items() if writable(value)}
        return visited(Replaced(known), copied(e)) if known else e

    def held(self, name: str, at: ast.expr) -> object:
        try:
            return self.named(name, at)
        except CompileError:
            return UNKNOWN_VALUE

    def keep_source(self, source: str, text: bool, maybe: bool) -> Written:
        self.kept.append(Written(source, text, maybe, len(self.kept)))
        return self.kept[-1]

    def text(self, e: ast.expr) -> object:
        try:
            return self.ordered(e)
        except CompileError:
            if unreadable(e):
                raise
            e = self.filled(e)
            return self.noted(e) if self.locals_read(e) else self.keep_source(tree_text(e), True, True)

    def noted(self, e: ast.expr) -> Written:
        if not self.noting or self.locals_read(e) & set().union(*self.bound):
            raise self.local_text(e) from None
        self.notes.append(e)
        return self.keep_source(f"_argp_notes[{len(self.notes) - 1}]", True, True)

    def local_text(self, e: ast.expr) -> CompileError:
        name = min(self.locals_read(e))
        return fail(
            e,
            f"this text reads `{name}`, a local variable, and the parser is read when the program is compiled",
            "make the parser in the function that calls `parse_args()`, outside loops, and give it this text there",
        )

    def type_spec(self, node: ast.expr) -> TypeSpec:
        if isinstance(node, ast.Name) and node.id in NAMED_CONVS:
            return TypeSpec(NAMED_CONVS[node.id], node.id, node.id, node.id)
        path = dotted_name(node)
        if path in ("Path", "pathlib.Path"):
            return TypeSpec(CONV_PATH, "Path", path, path)
        if path in READERS:
            return TypeSpec(CONV_FUNC, path.rpartition(".")[2], READERS[path], path)
        if named(node, self.functions):
            return self.function_type(self.functions[node.id], node)
        found = self.held_type(node) if isinstance(node, ast.Name | ast.Subscript) else None
        if found is not None:
            return found
        raise fail(
            node,
            "`type=` takes `int`, `float`, `str`, `Path` or a function of the program, "
            "which is checked at compile time",
            "write a function that takes the text and returns the value, both with their types",
        )

    def held_type(self, node: ast.expr) -> TypeSpec | None:
        try:
            found = self.literal(node)
        except CompileError:
            return None
        if isinstance(found, FuncRef):
            return self.function_type(self.functions[found.name], node)
        if isinstance(found, Written) and found.source != tree_text(node):
            return self.type_spec(parsed_at(found.source, node))
        name = found.__name__ if isinstance(found, type) else ""
        return TypeSpec(NAMED_CONVS[name], name, name, name) if name in NAMED_CONVS else None

    def function_type(self, function: Function, at: ast.expr) -> TypeSpec:
        given = function.args
        if len(given.args) != 1 or given.defaults or given.vararg or given.kwarg or given.kwonlyargs:
            raise fail(at, f"`{function.name}` takes one `str` parameter, as a `type=` function does")
        if function.returns is None:
            raise fail(at, f"`{function.name}` is a `type=` function, so its return type is written")
        return TypeSpec(CONV_FUNC, function.name, tree_text(function.returns), function.name)

    def formatter(self, node: ast.expr) -> object:
        if isinstance(node, ast.Attribute) and is_argparse(node, node.attr) and node.attr in FORMATTERS:
            return getattr(argparse, node.attr)
        if isinstance(node, ast.Lambda) and isinstance(node.body, ast.Call):
            made = self.formatter(node.body.func)
            return type("Laid", (made,), self.layout(node.body, node.args)) if isinstance(made, type) else made
        found = self.classes.get(node.id) if isinstance(node, ast.Name) else None
        if found is not None and joins_formatters(found):
            started = base_call(found)
            options = {} if started is None else self.layout(*started)
            return type(found.name, tuple(self.formatter(base) for base in found.bases), options)
        raise fail(
            node,
            f"`formatter_class` is one of {', '.join(f'`argparse.{n}`' for n in FORMATTERS)}, a class that only "
            "joins them, or a lambda that calls one",
            "write `lambda prog: argparse.HelpFormatter(prog, max_help_position=40)` for another layout",
        )

    def layout(self, call: ast.Call, given: ast.arguments) -> dict[str, object]:
        written = {str(kw.arg): kw.value for kw in call.keywords if kw.arg not in (None, "prog")}
        own = parameter_names(given)
        known = hands_program_on(call, given) and not any(loaded_names(size) & own for size in written.values())
        sizes = {name: self.literal(size) for name, size in written.items()} if known else {}
        if not known or not all(name in SIZES and type(size) is int and size > 0 for name, size in sizes.items()):
            raise fail(call, "a formatter takes the name of the program, `max_help_position=` and `width=`")
        return {LAID_OUT: {SIZES[name]: size for name, size in sizes.items()}}


def hands_program_on(call: ast.Call, given: ast.arguments) -> bool:
    passed = [a.value if isinstance(a, ast.Starred) else a for a in call.args]
    passed += [kw.value for kw in call.keywords if kw.arg in (None, "prog")]
    names = [e.id if isinstance(e, ast.Name) else "" for e in passed]
    own = parameter_names(given)
    packed = None if given.kwarg is None else given.kwarg.arg
    return len(call.args) <= 1 and ("prog" if "prog" in own else packed) in names and own.issuperset(names)


def once_stored(node: ast.AST) -> set[str]:
    sites = scope_table(node).sites if isinstance(node, Function) else {}
    once = {name for name, places in sites.items() if len(places) == 1}
    return {name for name in once if not any(changes(part, name) for part in walk(node))}


def written_body(node: ast.ClassDef | ast.FunctionDef) -> list[ast.stmt]:
    return [s for s in undocumented(node.body) if not isinstance(s, ast.Pass)]


def base_call(node: ast.ClassDef) -> tuple[ast.Call, ast.arguments] | None:
    body = written_body(node)
    if len(body) != 1 or not isinstance(body[0], ast.FunctionDef) or body[0].name != "__init__":
        return None
    inner = written_body(body[0])
    found = method_call(inner[0].value) if len(inner) == 1 and isinstance(inner[0], ast.Expr) else None
    if found is None or found[1].attr != "__init__" or called_name(found[1].value) != "super":
        return None
    return found[0], body[0].args


def joins_formatters(node: ast.ClassDef) -> bool:
    plain = not written_body(node) or base_call(node) is not None
    return bool(node.bases) and plain and all(any(is_argparse(b, f) for f in FORMATTERS) for b in node.bases)
