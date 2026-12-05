import ast
from dataclasses import dataclass, field
from enum import Enum

from typethon.format_spec import FormatField
from typethon.resolve import Bindings
from typethon.types import Fields, Kind, Mode, OptT, Type


class TupleLoop(Enum):
    LIST = "list"
    ENUMERATE = "enumerate"
    ZIP = "zip"
    ITEMS = "items"


class Gather(Enum):
    LIST = "list"
    ANY = "any"
    ALL = "all"
    JOIN = "join"


class DictView(Enum):
    KEYS = "keys"
    VALS = "vals"


class Collect(ast.stmt):
    _fields = ("value",)
    value: ast.expr

    def __init__(self, target: str, value: ast.expr, mode: Gather, node: ast.AST) -> None:
        super().__init__()
        self.value = value
        self.target = target
        self.mode = mode
        ast.copy_location(self, node)


@dataclass
class Var:
    kind: Kind
    type: Type
    name: str


@dataclass
class Param:
    name: str
    type: Type
    mode: Mode
    default: ast.expr | None = None


@dataclass
class Func:
    name: str
    params: list[Param]
    ret: Type
    node: ast.FunctionDef
    vars: dict[str, Var] = field(default_factory=dict)
    mutable_borrows: set[str] = field(default_factory=set)
    owner: str | None = None


@dataclass
class Class:
    name: str
    fields: dict[str, Type]
    node: ast.ClassDef
    defaults: dict[str, ast.expr] = field(default_factory=dict)


@dataclass
class Program:
    classes: dict[str, Class]
    class_order: list[str]
    funcs: dict[str, Func]
    types: dict[ast.expr, Type]
    uses: dict[ast.expr, Mode]
    calls: dict[ast.Call, tuple[str, str]]
    arguments: dict[ast.Call, list[ast.expr]]
    tuple_indexes: dict[ast.Subscript, int]
    range_loops: set[ast.For]
    swaps: set[ast.Assign]
    fresh_subscripts: set[ast.Subscript]
    dict_loops: dict[ast.For, DictView]
    wraps: dict[ast.expr, OptT]
    unwrapped: set[ast.Name]
    unpacks: set[ast.Assign]
    tuple_loops: dict[ast.For, TupleLoop]
    reversed_loops: set[ast.For]
    truthy: set[ast.expr]
    comprehensions: dict[ast.expr, tuple[str, ast.For, Gather]]
    formats: dict[ast.FormattedValue, FormatField]
    joins: set[ast.Call]
    receivers: set[ast.Call]
    bindings: Bindings

    def fields(self) -> Fields:
        return {name: c.fields for name, c in self.classes.items()}


class CheckContext:
    classes: dict[str, Class]
    funcs: dict[str, Func]
    bindings: Bindings

    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        raise NotImplementedError

    def condition(self, test: ast.expr) -> None:
        raise NotImplementedError

    def place_type(self, e: ast.expr) -> Type:
        raise NotImplementedError

    def is_variable_place(self, e: ast.expr) -> bool:
        raise NotImplementedError

    def base_type(self, base: ast.expr) -> Type:
        raise NotImplementedError

    def variable_place(self, e: ast.expr) -> Type | None:
        raise NotImplementedError

    def unnarrowed(self, e: ast.expr) -> Type:
        raise NotImplementedError

    def current(self) -> Func:
        raise NotImplementedError

    def check_name(self, name: str, node: ast.AST) -> None:
        raise NotImplementedError

    def loop(self, body: list[ast.stmt]) -> None:
        raise NotImplementedError

    def block(self, body: list[ast.stmt]) -> None:
        raise NotImplementedError

    def variable(self, target: ast.Name) -> tuple[Func, Var | None]:
        raise NotImplementedError

    def list_literal(self, e: ast.List | ast.Tuple, expected: Type | None) -> Type:
        raise NotImplementedError

    def define_local(self, name: str, t: Type, spelling: str) -> None:
        self.current().vars[name] = Var(Kind.LOCAL, t, spelling)
