import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.natives import PREFIX
from typethon.middle.program import Rewrite
from typethon.middle.types import (
    BOOL,
    FLOAT,
    FROM_ANY,
    INT,
    JSONV,
    KEEP_ANY,
    NONE,
    OPEN_ANY,
    STR,
    DictT,
    ListT,
    Mode,
    OptT,
    Type,
    UnionT,
    json_shaped,
    present,
    runtime_class,
)
from typethon.syntax.astutil import access_path, compares_identity, leaves, placed
from typethon.syntax.walk import Visitor
from typethon.typeck.context import CheckContext, Narrowed

HELD = ".*"
EXCLUDED = ".!"
KIND_TYPES: dict[str, Type] = {
    "dict": DictT(STR, JSONV),
    "list": ListT(JSONV),
    "str": STR,
    "int": INT,
    "float": FLOAT,
    "bool": BOOL,
}
TABLES = ("dict", "list")
SHOWN = (*TABLES, "int")
WHOLE = tuple(KIND_TYPES)
READS = {"isinstance": WHOLE, "type": WHOLE, "len": TABLES, "print": SHOWN, "str": SHOWN, "repr": SHOWN}
CHANGES = (
    "update",
    "append",
    "pop",
    "extend",
    "insert",
    "remove",
    "sort",
    "reverse",
    "clear",
    "setdefault",
    "popitem",
)


def whole_path(key: str) -> str:
    return key.split(HELD)[0].split(EXCLUDED)[0]


def instances_of(name: str) -> str:
    return "int|bool" if name == "int" else name


def read_by(f: ast.expr) -> tuple[str, ...]:
    if isinstance(f, ast.Attribute):
        return WHOLE if f.attr == "deepcopy" else ()
    if not isinstance(f, ast.Name):
        return ()
    return WHOLE if f.id.startswith(PREFIX) else READS.get(f.id, ())


class KeptReads(Visitor):
    def __init__(self, kept: dict[ast.expr, tuple[str, ...]]) -> None:
        self.kept = kept

    def keep(self, e: ast.expr | None, kinds: tuple[str, ...]) -> None:
        for leaf in [] if e is None else leaves(e):
            if len(kinds) > len(self.kept.get(leaf, ())):
                self.kept[leaf] = kinds

    def keep_path(self, e: ast.expr) -> None:
        for part in access_path(e):
            self.keep(part, WHOLE)

    def visit_Call(self, node: ast.Call) -> None:
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr in CHANGES:
            self.keep_path(f.value)
        elif isinstance(f, ast.Attribute) and f.attr == "get":
            self.keep(f.value, TABLES)
        for a in node.args:
            self.keep(a, read_by(f))
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        if not isinstance(node.ctx, ast.Load):
            self.keep_path(node.value)
        elif not isinstance(node.slice, ast.Slice):
            self.keep(node.value, TABLES)
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        self.keep(node.left, WHOLE if compares_identity(node) else TABLES)
        for side in node.comparators:
            self.keep(side, TABLES)
        self.generic_visit(node)

    def visit_FormattedValue(self, node: ast.FormattedValue) -> None:
        if node.format_spec is None:
            self.keep(node.value, SHOWN)
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign | ast.AnnAssign | ast.NamedExpr | ast.Return) -> None:
        self.keep(node.value, TABLES)
        self.generic_visit(node)

    visit_AnnAssign = visit_NamedExpr = visit_Return = visit_Assign


class AnyValues(CheckContext):
    kept: dict[ast.expr, tuple[str, ...]]
    scanned: set[ast.AST]
    whole: set[ast.expr]

    def start_any_values(self) -> None:
        self.kept = {}
        self.scanned, self.whole, self.opened_reads = set(), set(), set()

    def any_held(self, e: ast.expr) -> Type | None:
        key = self.path_key(e) if self.narrowed and isinstance(e, ast.Name | ast.Attribute) else None
        if key is None:
            return None
        scalar = all(f"{key}{EXCLUDED}{name}" in self.narrowed for name in TABLES)
        return self.narrowed.get(f"{key}{HELD}", JSONV if scalar else None)

    def same_value(self, key: str, value: ast.expr) -> Narrowed:
        source = self.path_key(value)
        if source is None:
            return {}
        known = {k: t for k, t in self.narrowed.items() if k.startswith((f"{source}{HELD}", f"{source}{EXCLUDED}"))}
        return {f"{key}{k.removeprefix(source)}": t for k, t in known.items()}

    def stays_any(self, e: ast.expr, t: Type) -> bool:
        node = self.current().node
        if node not in self.scanned:
            self.scanned.add(node)
            KeptReads(self.kept).visit(node)
        return runtime_class(t) in self.kept.get(e, ())

    def opened(self, e: ast.expr) -> bool:
        t = self.any_held(e)
        return t is not None and e not in self.whole and not self.stays_any(e, t)

    def opening(self, e: ast.expr, expected: Type | None, use: Mode) -> tuple[str, Type] | None:
        t = self.any_held(e)
        if t is None:
            return None
        self.json_calls.pop(e, None)
        self.value_reads.pop(e, None)
        self.opened_reads.discard(e)
        conversion = None if self.stays_any(e, t) else self.any_read(e, t, expected, use)
        if conversion is None:
            self.whole.add(e)
            return None
        self.whole.discard(e)
        kept = conversion == KEEP_ANY
        if not kept:
            self.opened_reads.add(e)
        return conversion, JSONV if kept else t

    def any_read(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> str | None:
        if use is Mode.INOUT:
            self.kill_paths({self.path_key(e)}, set())
            return None
        table = isinstance(t, DictT | ListT)
        kept = expected == JSONV or (expected is None and t in (INT, JSONV))
        if use is Mode.OWN and not table and kept:
            return KEEP_ANY
        if t == JSONV or self.takes_any(e, t, expected):
            return None
        return OPEN_ANY if table else FROM_ANY

    def takes_any(self, e: ast.expr, t: Type, expected: Type | None) -> bool:
        wanted = present(expected)
        if expected is None or wanted is None or wanted == JSONV:
            return wanted == JSONV
        exact = not isinstance(expected, OptT | UnionT)
        if exact and (e in self.hinted or not json_shaped(expected, self.record_names())):
            return False
        name = runtime_class(wanted)
        fits = name == runtime_class(t) or name not in KIND_TYPES
        if fits:
            self.hinted.discard(e)
        return fits

    def rewrap(self, e: ast.expr, expected: Type) -> Type:
        return self.any_conversion(e, FROM_ANY, expected)

    def kind_test(self, e: ast.expr, value: ast.expr, names: list[str], kinds: str, negate: bool = False) -> Type:
        wanted = placed(ast.Constant(kinds), e)
        call, _ = self.operator_call(e, "is_kind", value, [wanted], JSONV)
        self.rewrites[e] = Rewrite(call, negate=negate)
        key = self.path_key(value)
        if key is None:
            return BOOL
        others: Narrowed = {f"{key}{EXCLUDED}{name}": NONE for name in TABLES if name in names}
        held: Narrowed = {} if set(names) & set(TABLES) else {f"{key}{EXCLUDED}{name}": NONE for name in TABLES}
        if len(names) == 1:
            held = {f"{key}{HELD}": KIND_TYPES[names[0]]}
        elif held:
            held[f"{key}{HELD}"] = JSONV
        self.instance_tests[e] = (others, held) if negate else (held, others)
        return BOOL

    def any_test(self, e: ast.Call, value: ast.expr, tested: list[ast.Name]) -> Type:
        names = [name.id for name in tested]
        for name in names:
            if name not in KIND_TYPES:
                raise error_at(
                    value,
                    Code.INVALID_ARGUMENT_TYPE,
                    f"an `Any` holds a JSON value, so `isinstance` cannot tell whether it is a `{name}`",
                    help_only("test `dict`, `list`, `str`, `int`, `float` or `bool`, or compare it with None"),
                )
        return self.kind_test(e, value, names, "|".join(map(instances_of, names)))

    def type_test(self, e: ast.Compare) -> Type | None:
        call, right = e.left, e.comparators[0]
        if not self.is_type_call(call) or not isinstance(right, ast.Name) or right.id not in KIND_TYPES:
            return None
        assert isinstance(call, ast.Call)
        if len(call.args) != 1 or call.keywords or self.expr(call.args[0], None, Mode.READ) != JSONV:
            return None
        return self.kind_test(e, call.args[0], [right.id], right.id, isinstance(e.ops[0], ast.IsNot))
