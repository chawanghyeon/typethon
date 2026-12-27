import ast
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from contextlib import suppress
from dataclasses import dataclass

from typethon.middle.library import Libraries
from typethon.syntax.annotation_parts import name_of
from typethon.syntax.calls import calls_within
from typethon.syntax.declarations import classes_by_name, functions_by_name
from typethon.syntax.expressions import dotted_name, string_literal
from typethon.syntax.imports import Imported, imported_by
from typethon.syntax.names import is_dunder, is_store, names_within
from typethon.syntax.scopes import names_inside
from typethon.syntax.statements import assigned_name, assigned_targets, assigned_value, bare_constant
from typethon.syntax.walk import children, walk

Import = ast.Import | ast.ImportFrom
Function = ast.FunctionDef | ast.AsyncFunctionDef
TEXT, TABLE = "str", "dict"
PURE_CALLS = {
    *("bool", "bytes", "dict", "float", "frozenset", "int", "len", "list", "range", "set", "sorted", "str", "tuple"),
    *("abs", "all", "any", "chr", "enumerate", "map", "max", "min", "ord", "repr", "reversed", "round", "sum", "zip"),
    *("NewType", "TypeVar", "auto", "field"),
}
PURE_METHODS = {
    *(f"{TEXT}.{method}" for method in dir(str)),
    *(f"{TABLE}.{method}" for method in ("copy", "fromkeys", "get", "items", "keys", "values")),
    *(f"list.{method}" for method in ("copy", "count", "index")),
    *("set.copy", "set.union", "set.difference", "set.intersection"),
}
CHANGES = {
    *(f"list.{method}" for method in ("append", "clear", "extend", "insert", "reverse", "sort")),
    *(f"{TABLE}.{method}" for method in ("clear", "setdefault", "update")),
    *(f"set.{method}" for method in ("add", "clear", "discard", "update")),
}
NUMBERS = {"abs", "float", "int", "len", "max", "min", "ord", "round", "sum"}
FORMS = {"dict", "frozenset", "list", "set", "tuple", "type"}
PLAIN_BASES = {
    *("ABC", "Enum", "Generic", "IntEnum", "NamedTuple", "Protocol", "StrEnum", "TypedDict"),
    *("Exception", "RuntimeError", "ValueError", "int", "object", "str"),
}


def calls_run(e: ast.AST) -> list[ast.Call]:
    if isinstance(e, ast.Lambda):
        return []
    if isinstance(e, ast.Call):
        return calls_within(e)
    return [call for part in children(e) for call in calls_run(part)]


def held_constant(e: ast.expr) -> object:
    with suppress(ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return ast.literal_eval(e)
    return None


def first_part(e: ast.expr, at: object) -> bool:
    split = isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and e.func.attr in ("split", "rsplit")
    return split and bool(e.args) and at in (0, -1)


def held_in_loops(tree: ast.Module) -> set[str]:
    loops = [n for n in walk(tree) if isinstance(n, ast.comprehension)]
    return {n.id for loop in loops for n in names_within(loop.target)}


@dataclass(frozen=True)
class Reach:
    strict: bool
    imports: Callable[[Import], bool]
    in_project: Callable[[Imported], bool]
    elsewhere: Callable[[Imported, bool], bool]
    changed: Callable[[str], bool]


class QuietFile:
    def __init__(self, tree: ast.Module, libraries: Libraries, reach: Reach) -> None:
        self.strict, self.imports, self.elsewhere = reach.strict, reach.imports, reach.elsewhere
        self.changed = reach.changed
        found = [i for n in walk(tree) for i in imported_by(n)]
        self.projects = {i.local: i for i in found if not i.whole and reach.in_project(i)}
        self.pure = PURE_CALLS | PURE_METHODS | libraries.pure
        self.outside = libraries.outside
        self.given = {i.local: i.bound for n in walk(tree) for i in imported_by(n)}
        assigned = [(assigned_name(s) or "", assigned_value(s)) for s in tree.body]
        lambdas = {name: e for name, e in assigned if isinstance(e, ast.Lambda)}
        functions, classes = functions_by_name(tree.body), classes_by_name(tree.body)
        self.own: dict[str, ast.AST] = {**lambdas, **functions, **classes}
        self.stored = Counter(n.id for n in walk(tree) if is_store(n))
        self.hidden = names_inside(tree) | held_in_loops(tree)
        self.held = {name: e for name, e in assigned if e is not None and self.stored[name] == 1}
        self.kinds: dict[str, str] = {}
        self.known: dict[str, bool] = {}

    def is_quiet(self, node: ast.stmt) -> bool:
        return getattr(self, f"stmt_{type(node).__name__}", self.stmt_Other)(node)

    def block(self, body: Iterable[ast.stmt]) -> bool:
        return all(map(self.is_quiet, body))

    def path(self, e: ast.expr) -> str | None:
        name = dotted_name(e)
        if name is None:
            return None
        root, dot, rest = name.partition(".")
        return self.given.get(root, root) + dot + rest

    def is_pure(self, path: str) -> bool:
        root, _, rest = path.partition(".")
        return path in self.pure or (root in sys.stdlib_module_names and rest in self.pure)

    def kind(self, e: ast.expr) -> str | None:
        if isinstance(e, ast.JoinedStr) or string_literal(e) is not None:
            return TEXT
        if isinstance(e, ast.Dict | ast.DictComp):
            return TABLE
        if isinstance(e, ast.List | ast.ListComp | ast.Set | ast.SetComp):
            return "list" if isinstance(e, ast.List | ast.ListComp) else "set"
        if isinstance(e, ast.Name):
            return self.kinds.get(e.id)
        if isinstance(e, ast.Call):
            return self.made(e)
        inner = e.left if isinstance(e, ast.BinOp) else e.value if isinstance(e, ast.Attribute) else None
        return None if inner is None else self.kind(inner)

    def made(self, call: ast.Call) -> str | None:
        path = self.path(call.func)
        if path is not None and self.is_pure(path):
            return path
        owner = self.kind(call.func.value) if isinstance(call.func, ast.Attribute) else None
        return None if owner == TABLE else owner

    def runs_quietly(self, name: str) -> bool:
        if name not in self.known:
            self.known[name] = True
            self.known[name] = self.runs(self.own[name])
        return self.known[name]

    def runs(self, node: ast.AST) -> bool:
        if isinstance(node, ast.Lambda):
            return self.value(node.body)
        if isinstance(node, Function):
            return self.block(node.body)
        assert isinstance(node, ast.ClassDef)
        bases = {name_of(b.value if isinstance(b, ast.Subscript) else b) for b in node.bases}
        special = [f for f in node.body if isinstance(f, Function) and (is_dunder(f.name) or f.decorator_list)]
        plain = bases <= PLAIN_BASES | self.own.keys()
        return plain and self.names(node.bases) and all(self.block(f.body) for f in special)

    def gives(self, name: str, called: bool) -> bool:
        if name in self.own:
            return self.runs_quietly(name)
        return self.elsewhere(self.projects[name], called) if name in self.projects else not called

    def names(self, parts: Iterable[ast.AST]) -> bool:
        return all(self.gives(n.id, called=False) for part in parts for n in names_within(part))

    def call(self, call: ast.Call) -> bool:
        if not self.names([call]):
            return False
        path = self.path(call.func)
        if isinstance(call.func, ast.Name) and call.func.id in self.projects:
            return self.gives(call.func.id, called=True)
        if path in self.own or (path is not None and self.is_pure(path)):
            return True
        func = call.func
        return isinstance(func, ast.Attribute) and f"{self.kind(func.value)}.{func.attr}" in self.pure

    def meant(self, e: ast.expr) -> ast.expr:
        known = isinstance(e, ast.Name) and e.id not in self.hidden
        return self.held.get(e.id, e) if known else e

    def is_form(self, e: ast.expr) -> bool:
        path = self.path(e) or ""
        written = isinstance(self.own.get(path), ast.ClassDef) or path in FORMS
        return written or path.partition(".")[0] in sys.stdlib_module_names

    def holds(self, e: ast.expr, key: ast.expr) -> bool:
        held, at = self.meant(e), held_constant(key)
        if isinstance(held, ast.Dict):
            return at is not None and any(k is not None and held_constant(k) == at for k in held.keys)
        if not isinstance(at, int):
            return False
        if isinstance(held, ast.List | ast.Tuple):
            starred = any(isinstance(item, ast.Starred) for item in held.elts)
            return not starred and -len(held.elts) <= at < len(held.elts)
        of_path = isinstance(held, ast.Attribute) and held.attr == "parents"
        return of_path or first_part(held, at)

    def ends(self, e: ast.AST) -> bool:
        if isinstance(e, ast.Subscript):
            return isinstance(e.slice, ast.Slice) or self.is_form(e.value) or self.holds(e.value, e.slice)
        if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Div | ast.FloorDiv | ast.Mod):
            return bool(held_constant(self.meant(e.right))) or self.kind(e.left) not in (None, *NUMBERS)
        return True

    def value(self, e: ast.expr | None) -> bool:
        if e is None:
            return True
        if self.strict and not all(map(self.ends, walk(e))):
            return False
        read = {self.path(n) or "" for n in walk(e) if isinstance(n, ast.Name | ast.Attribute)}
        return self.outside.isdisjoint(read) and not any(map(self.changed, read)) and all(map(self.call, calls_run(e)))

    def stores(self, targets: list[ast.expr]) -> bool:
        own = not any(n.id in self.given for target in targets for n in names_within(target))
        return own and all(
            map(self.value, [part for target in targets for part in children(target) if isinstance(part, ast.expr)])
        )

    def remember(self, node: ast.Assign | ast.AnnAssign) -> None:
        name, value = assigned_name(node), assigned_value(node)
        if name is None or value is None or name in self.hidden or self.stored[name] != 1:
            return
        kind = self.kind(value)
        if kind is not None:
            self.kinds[name] = kind

    def stmt_Expr(self, node: ast.Expr) -> bool:
        call = node.value
        if bare_constant(node) or not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
            return bare_constant(node) or self.value(call)
        owner, method = call.func.value, call.func.attr
        held = isinstance(owner, ast.Name) and f"{self.kinds.get(owner.id)}.{method}" in CHANGES
        given = [*call.args, *(kw.value for kw in call.keywords)]
        return self.value(call) or (held and self.names(given) and all(map(self.value, given)))

    def stmt_Assert(self, node: ast.Assert) -> bool:
        return not self.strict and self.value(node.test) and self.value(node.msg)

    def stmt_Delete(self, node: ast.Delete) -> bool:
        return not self.strict and self.stores(node.targets)

    def stmt_Other(self, node: ast.stmt) -> bool:
        return isinstance(node, ast.Pass) or bare_constant(node)

    def stmt_Import(self, node: Import) -> bool:
        return self.imports(node)

    stmt_ImportFrom = stmt_Import

    def stmt_Assign(self, node: ast.Assign | ast.AnnAssign) -> bool:
        self.remember(node)
        return self.value(node.value) and self.stores(assigned_targets(node))

    stmt_AnnAssign = stmt_Assign

    def stmt_AugAssign(self, node: ast.AugAssign) -> bool:
        return self.value(node.value) and self.stores([node.target])

    def stmt_Return(self, node: ast.Return) -> bool:
        return self.value(node.value)

    def stmt_If(self, node: ast.If) -> bool:
        return self.value(node.test) and self.block([*node.body, *node.orelse])

    def stmt_For(self, node: ast.For) -> bool:
        return self.value(node.iter) and self.stores([node.target]) and self.block([*node.body, *node.orelse])

    def stmt_Try(self, node: ast.Try) -> bool:
        caught = [s for handler in node.handlers for s in handler.body]
        return self.block([*node.body, *caught, *node.orelse, *node.finalbody])

    def stmt_FunctionDef(self, node: Function) -> bool:
        defaults = [*node.args.defaults, *node.args.kw_defaults]
        return self.names(node.decorator_list) and all(map(self.value, defaults))

    stmt_AsyncFunctionDef = stmt_FunctionDef

    def stmt_ClassDef(self, node: ast.ClassDef) -> bool:
        return self.names(node.decorator_list) and self.block(node.body)
