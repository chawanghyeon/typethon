import ast
from dataclasses import dataclass, field

from typethon.types import Kind, Mode, OptT, Type


@dataclass
class Var:
    kind: Kind
    type: Type


@dataclass
class Param:
    name: str
    type: Type
    mode: Mode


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


@dataclass
class Program:
    classes: dict[str, Class]
    class_order: list[str]
    funcs: dict[str, Func]
    types: dict[ast.expr, Type]
    uses: dict[ast.expr, Mode]
    calls: dict[ast.Call, tuple[str, str]]
    range_loops: set[ast.For]
    swaps: set[ast.Assign]
    substrings: set[ast.Subscript]
    dict_loops: dict[ast.For, str]
    wraps: dict[ast.expr, OptT]
    unwrapped: set[ast.Name]
    unpacks: set[ast.Assign]
    tuple_loops: dict[ast.For, str]
    truthy: set[ast.expr]

    def fields(self) -> dict[str, dict[str, Type]]:
        return {name: c.fields for name, c in self.classes.items()}
