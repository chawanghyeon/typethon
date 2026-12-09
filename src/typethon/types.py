import ast
from dataclasses import dataclass
from enum import Enum
from types import UnionType

from typethon.codes import Code
from typethon.errors import error_at


@dataclass(frozen=True)
class Prim:
    name: str


@dataclass(frozen=True)
class ListT:
    elem: "Type"


@dataclass(frozen=True)
class DictT:
    key: "Type"
    value: "Type"


@dataclass(frozen=True)
class SetT:
    elem: "Type"


@dataclass(frozen=True)
class ClassT:
    name: str


@dataclass(frozen=True)
class DynT:
    name: str


@dataclass(frozen=True)
class EnumT:
    name: str


@dataclass(frozen=True)
class OptT:
    inner: "Type"


@dataclass(frozen=True)
class TupleT:
    elems: tuple["Type", ...]


Type = Prim | ListT | DictT | SetT | ClassT | DynT | EnumT | OptT | TupleT
Leaf = Type | type[EnumT]

INT = Prim("int")
FLOAT = Prim("float")
BOOL = Prim("bool")
STR = Prim("str")
NONE = Prim("None")
EXCEPTION = Prim("exception")

PRIMS = {"int": INT, "float": FLOAT, "bool": BOOL, "str": STR}
SCALARS = tuple(PRIMS.values())
NUMBERS = (INT, FLOAT)
KEYS: tuple[Leaf, ...] = (INT, STR, BOOL, EnumT)
VALUES: tuple[Leaf, ...] = (*SCALARS, EnumT)
KEY_KINDS = "int, str, bool, an enum or a tuple of them"


Fields = dict[str, dict[str, Type]]
INT_MIN = -(2**63)
INT_MAX = 2**63 - 1


def leaves_64_bits(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and not INT_MIN <= value <= INT_MAX


class Mode(Enum):
    READ = "read"
    INOUT = "inout"
    OWN = "own"


class Kind(Enum):
    RETURN = "return place"
    TEMP = "temporary"
    LOCAL = "local"
    READ = "read parameter"
    INOUT = "inout parameter"
    OWN = "own parameter"
    LOOP = "loop variable"
    ITER = "loop iterator"
    BORROW = "borrowing variable"
    UPDATE = "augmented assignment target"
    INDEXED = "indexed item"


def embedded(t: Type) -> list[Type]:
    if isinstance(t, OptT):
        return [t.inner]
    if isinstance(t, TupleT):
        return list(t.elems)
    return []


def dict_fields(t: DictT) -> dict[str, ListT]:
    return {"keys": ListT(t.key), "vals": ListT(t.value), "gone": ListT(BOOL)}


def components(t: Type) -> list[Type]:
    if isinstance(t, ListT | SetT):
        return [t.elem]
    if isinstance(t, DictT):
        return [t.key, t.value]
    return embedded(t)


def made_of(t: Type, leaves: tuple[Leaf, ...], through: type | UnionType) -> bool:
    if isinstance(t, through):
        return all(made_of(c, leaves, through) for c in components(t))
    return any(isinstance(t, leaf) if isinstance(leaf, type) else t == leaf for leaf in leaves)


def immutable(t: Type) -> bool:
    return made_of(t, VALUES, OptT | TupleT)


def hashable(t: Type) -> bool:
    return made_of(t, KEYS, TupleT)


def searchable(t: Type) -> bool:
    return made_of(t, KEYS, ListT | TupleT)


def ordered(t: Type) -> bool:
    return made_of(t, SCALARS, ListT | TupleT)


def shared_items(t: Type) -> list[Type]:
    return [item for item in components(t) if not immutable(item)]


def stored(t: Type, node: ast.AST) -> Type:
    if t == NONE:
        raise error_at(node, Code.INVALID_ASSIGNMENT, "this call returns None and has no value to store")
    return t


def set_type(elem: Type, node: ast.AST) -> SetT:
    if not hashable(elem):
        raise error_at(node, Code.INVALID_KEY_TYPE, f"set items must be {KEY_KINDS}, got {show(elem)}")
    return SetT(elem)


def dict_type(key: Type, value: Type, node: ast.AST) -> DictT:
    if not hashable(key):
        raise error_at(node, Code.INVALID_KEY_TYPE, f"dict keys must be {KEY_KINDS}, got {show(key)}")
    return DictT(key, value)


COPIED_KINDS: dict[type, tuple[str, str]] = {
    ListT: ("lists", "append `copy.deepcopy` of each item in a loop"),
    TupleT: ("tuples", "build the tuple from `copy.deepcopy` of each item"),
    DictT: ("dicts", "store `copy.deepcopy` of each value in a loop"),
}


def copied_items(seq: ListT | TupleT | DictT, node: ast.AST, operation: str = "`+`") -> Type:
    shared = shared_items(seq)
    if shared:
        kind, advice = COPIED_KINDS[type(seq)]
        raise error_at(
            node,
            Code.SHARED_REFERENCE,
            f"{operation} puts the same {show(shared[0])} objects in both {kind} in CPython; {advice}",
        )
    return seq


def copy_call(t: Type, text: str) -> str:
    if t == STR:
        return f"str({text})"
    if isinstance(t, ListT | DictT | SetT) and not shared_items(t):
        return f"{text}.copy()"
    return f"copy.deepcopy({text})"


def sized(t: Type) -> bool:
    return t == STR or isinstance(t, ListT | DictT | SetT | TupleT)


def is_copy(t: Type) -> bool:
    return made_of(t, (INT, FLOAT, BOOL, EnumT), OptT | TupleT)


def present(t: Type | None) -> Type | None:
    return t.inner if isinstance(t, OptT) else t


def show(t: Type) -> str:
    if isinstance(t, ListT):
        return f"list[{show(t.elem)}]"
    if isinstance(t, DictT):
        return f"dict[{show(t.key)}, {show(t.value)}]"
    if isinstance(t, SetT):
        return f"set[{show(t.elem)}]"
    if isinstance(t, OptT):
        return f"{show(t.inner)} | None"
    if isinstance(t, TupleT):
        return f"tuple[{', '.join(show(e) for e in t.elems)}]"
    return t.name


COMPOUND = ListT | DictT | SetT | OptT | TupleT | ClassT | DynT


def printable(t: Type) -> bool:
    return made_of(t, VALUES, COMPOUND)


EXCEPTIONS = {
    "Exception": "BaseException",
    "ArithmeticError": "Exception",
    "ZeroDivisionError": "ArithmeticError",
    "OverflowError": "ArithmeticError",
    "LookupError": "Exception",
    "IndexError": "LookupError",
    "KeyError": "LookupError",
    "ValueError": "Exception",
    "TypeError": "Exception",
    "AssertionError": "Exception",
    "RuntimeError": "Exception",
    "NotImplementedError": "RuntimeError",
    "RecursionError": "RuntimeError",
    "MemoryError": "Exception",
}


def ancestors(name: str, bases: dict[str, str]) -> list[str]:
    parents = {**EXCEPTIONS, **bases}
    line = [name]
    while line[-1] in parents:
        line.append(parents[line[-1]])
    return line
