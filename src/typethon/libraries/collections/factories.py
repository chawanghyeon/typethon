import ast
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import repeat

from typethon.syntax.annotation_parts import subscripts
from typethon.syntax.astutil import placed, relocated
from typethon.syntax.expressions import named
from typethon.syntax.new_nodes import loaded, whole
from typethon.syntax.scopes import NameMap
from typethon.syntax.walk import Transformer, copied

CLONE = "defaultdict_of_"
KEY_VAR = "K"
VALUE_VARS = ("V", "W", "X", "Y")
FREE_VARS = {name: f"${name}" for name in VALUE_VARS}
EXTRA_VARS = tuple(FREE_VARS.values())
CUSTOM = "custom_"
HEADS: dict[str, tuple[int, str, str]] = {
    "int": (0, "0", "int"),
    "float": (0, "0.0", "float"),
    "str": (0, '""', "str"),
    "bool": (0, "False", "bool"),
    "bytes": (0, 'b""', "bytes"),
    "list": (1, "[]", "list"),
    "set": (1, "set()", "set"),
    "dict": (2, "{}", "dict"),
    "deque": (1, "deque()", "collections.deque"),
    "Counter": (1, "Counter()", "collections.Counter"),
    "OrderedDict": (2, "OrderedDict()", "collections.OrderedDict"),
}
NUMBERS = {"Decimal": "decimal", "Fraction": "fractions", "timedelta": "datetime"}
LIBRARY_HEADS = ("deque", "Counter", "OrderedDict")
TEMPLATE = "defaultdict"
BUILTIN_HEADS = ("int", "float", "str", "bool", "bytes", "list", "set", "dict")


@dataclass(frozen=True)
class Factory:
    head: str
    view: ast.expr
    value: ast.expr
    free: tuple[str, ...]
    made: ast.expr
    shown: str | None
    builtin: bool
    index: int = 0

    @property
    def key(self) -> str:
        suffix = f"_{self.index}" if self.index else ""
        return self.head if self.builtin else f"{CUSTOM}{self.head}{suffix}"

    @property
    def sign(self) -> str:
        return ast.dump(self.view) + ast.dump(self.made)


def value_type(text: str) -> ast.expr:
    return NameMap(FREE_VARS).visit(ast.parse(text, mode="eval").body)


def builtin_factory(head: str) -> Factory:
    count = HEADS[head][0]
    view = value_type(head if count == 0 else f"{head}[{', '.join(VALUE_VARS[:count])}]")
    made = ast.parse(HEADS[head][1], mode="eval").body
    return Factory(head, view, copied(view), EXTRA_VARS[:count], made, f"<class '{HEADS[head][2]}'>", True)


SCALAR_NAMES = {bool: "bool", int: "int", float: "float", str: "str"}


def constant_type(e: ast.expr | None) -> str | None:
    if isinstance(e, ast.JoinedStr):
        return "str"
    return SCALAR_NAMES.get(type(e.value)) if isinstance(e, ast.Constant) else None


def uniform_type(items: Sequence[ast.expr | None]) -> str | None:
    kinds = {constant_type(item) for item in items}
    return kinds.pop() if len(kinds) == 1 and None not in kinds else None


def display_type(e: ast.expr) -> tuple[str, tuple[str, ...]] | None:
    if (scalar := constant_type(e)) is not None:
        return scalar, ()
    if isinstance(e, ast.List | ast.Set):
        head = "list" if isinstance(e, ast.List) else "set"
        item = uniform_type(e.elts)
        return (f"{head}[V]", EXTRA_VARS[:1]) if not e.elts else (f"{head}[{item}]", ()) if item else None
    if isinstance(e, ast.Dict) and not e.keys:
        return "dict[V, W]", EXTRA_VARS[:2]
    if isinstance(e, ast.Dict):
        key, value = uniform_type(e.keys), uniform_type(e.values)
        return (f"dict[{key}, {value}]", ()) if key and value else None
    if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Mult) and isinstance(e.left, ast.List):
        found = display_type(e.left)
        counted = isinstance(e.right, ast.Constant) and type(e.right.value) is int
        return found if found is not None and not found[1] and counted else None
    return None


def bind_pattern(pattern: ast.expr, given: ast.expr, free: Collection[str], found: dict[str, ast.expr]) -> bool:
    if named(pattern, free):
        known = found.setdefault(pattern.id, given)
        return ast.dump(known) == ast.dump(given)
    if type(pattern) is not type(given) or not isinstance(pattern, ast.Subscript):
        return ast.dump(pattern) == ast.dump(given)
    assert isinstance(given, ast.Subscript)
    parts, others = [pattern.value, *subscripts(pattern)], [given.value, *subscripts(given)]
    return len(parts) == len(others) and all(map(bind_pattern, parts, others, repeat(free), repeat(found)))


def shifted(view: ast.expr, free: tuple[str, ...]) -> tuple[ast.expr, tuple[str, ...]] | None:
    moved = {v: EXTRA_VARS[EXTRA_VARS.index(v) + 1] for v in free if v != EXTRA_VARS[-1]}
    if len(moved) != len(free):
        return None
    return NameMap(moved).visit(copied(view)), tuple(moved.values())


class Specialize(Transformer):
    def __init__(self, factory: Factory, name: str, renames: Mapping[str, str]) -> None:
        free = {hidden: renames.get(var, var) for var, hidden in FREE_VARS.items() if hidden in factory.free}
        named_in = NameMap({**renames, **free} if factory.builtin else free)
        self.value = named_in.visit(copied(factory.value))
        self.made = named_in.visit(copied(factory.made))
        self.shown = factory.shown
        self.params = [renames.get(KEY_VAR, KEY_VAR), *free.values()]
        self.name = name

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id == VALUE_VARS[0]:
            return relocated(copied(self.value), node)
        if node.id == TEMPLATE:
            return loaded(self.name, node)
        if node.id == "FACTORY":
            return relocated(ast.Constant(self.shown), node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == "made":
            return relocated(copied(self.made), node)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.generic_visit(node)
        node.name = self.name
        names: list[ast.expr] = [loaded(name, node) for name in self.params]
        params = whole(names, node)
        node.bases = [placed(ast.Subscript(loaded("Generic", node), params, ast.Load()), node)]
        if self.shown is None:
            node.body = [m for m in node.body if not (isinstance(m, ast.FunctionDef) and m.name == "__repr__")]
        return node


def specialized(
    template: ast.ClassDef, factory: Factory, name: str, renames: Mapping[str, str] | None = None
) -> ast.ClassDef:
    node = Specialize(factory, name, renames or {}).visit(copied(template))
    return ast.fix_missing_locations(node)
