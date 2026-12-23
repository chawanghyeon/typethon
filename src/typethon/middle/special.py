import ast
from dataclasses import dataclass

from typethon.middle.program import Class, Func
from typethon.middle.types import BOOL, FLOAT, INT, NONE, STR, ClassT, DynT, Type, components


@dataclass(frozen=True)
class Special:
    params: int | None
    result: Type | None
    same_class: bool = False


SPECIAL: dict[str, Special] = {
    "__str__": Special(0, STR),
    "__repr__": Special(0, STR),
    "__len__": Special(0, INT),
    "__bool__": Special(0, BOOL),
    "__eq__": Special(1, BOOL, same_class=True),
    "__lt__": Special(1, BOOL, same_class=True),
    "__le__": Special(1, BOOL, same_class=True),
    "__gt__": Special(1, BOOL, same_class=True),
    "__ge__": Special(1, BOOL, same_class=True),
    "__contains__": Special(1, BOOL),
    "__getitem__": Special(1, None),
    "__iter__": Special(0, None),
    "__setitem__": Special(2, NONE),
    "__delitem__": Special(1, NONE),
    "__call__": Special(None, None),
    "__add__": Special(1, None),
    "__sub__": Special(1, None),
    "__mul__": Special(1, None),
    "__neg__": Special(0, None),
    "__pos__": Special(0, None),
    "__and__": Special(1, None),
    "__or__": Special(1, None),
    "__xor__": Special(1, None),
    "__invert__": Special(0, None),
    "__truediv__": Special(1, None),
    "__floordiv__": Special(1, None),
    "__mod__": Special(1, None),
    "__pow__": Special(1, None),
    "__matmul__": Special(1, None),
    "__radd__": Special(1, None),
    "__rsub__": Special(1, None),
    "__rmul__": Special(1, None),
    "__rtruediv__": Special(1, None),
    "__rfloordiv__": Special(1, None),
    "__rmod__": Special(1, None),
    "__rpow__": Special(1, None),
    "__rmatmul__": Special(1, None),
    "__abs__": Special(0, None),
    "__int__": Special(0, INT),
    "__float__": Special(0, FLOAT),
    "__del__": Special(0, NONE),
    "__rand__": Special(1, None),
    "__ror__": Special(1, None),
    "__rxor__": Special(1, None),
}

CHANGING = ("__call__", "__iter__", "__getitem__", "__setitem__", "__delitem__")
GENERATED = ("__repr__", "__eq__")
BINARY: dict[type[ast.operator], str] = {
    ast.Add: "__add__",
    ast.Sub: "__sub__",
    ast.Mult: "__mul__",
    ast.BitAnd: "__and__",
    ast.BitOr: "__or__",
    ast.BitXor: "__xor__",
    ast.Div: "__truediv__",
    ast.FloorDiv: "__floordiv__",
    ast.Mod: "__mod__",
    ast.Pow: "__pow__",
    ast.MatMult: "__matmul__",
}
UNARY: dict[type[ast.unaryop], str] = {ast.USub: "__neg__", ast.UAdd: "__pos__", ast.Invert: "__invert__"}
REFLECTED = {op: name.replace("__", "__r", 1) for op, name in BINARY.items()}
CONVERTING = {"abs": "__abs__", "int": "__int__", "float": "__float__"}


def method_of(funcs: dict[str, Func], cls: str, name: str) -> Func | None:
    return funcs.get(f"{cls}.{name}")


def shown_by_class(funcs: dict[str, Func], classes: dict[str, Class], cls: str, kind: str) -> bool:
    if kind == "str" and method_of(funcs, cls, "__str__") is not None:
        return True
    if classes[cls].thrown and kind != "eq":
        return True
    needed = {"str": "__repr__", "repr": "__repr__", "eq": "__eq__"}[kind]
    generated = classes[cls].dataclass and (kind != "eq" or classes[cls].eq)
    return generated or method_of(funcs, cls, needed) is not None


def generated_from_fields(funcs: dict[str, Func], cls: str, kind: str) -> bool:
    if kind == "str" and method_of(funcs, cls, "__str__") is not None:
        return False
    return method_of(funcs, cls, "__eq__" if kind == "eq" else "__repr__") is None


def family(classes: dict[str, Class], t: ClassT | DynT) -> list[str]:
    if isinstance(t, ClassT):
        return [t.name]

    def lineage(name: str) -> list[str]:
        base = classes[name].base
        return [name] if base is None else [name, *lineage(base)]

    return [name for name in classes if t.name in lineage(name)]


def runs_user_code(funcs: dict[str, Func], classes: dict[str, Class], t: Type, names: tuple[str, ...]) -> bool:
    work, seen = [t], set()
    while work:
        t = work.pop()
        work += components(t)
        if not isinstance(t, ClassT | DynT):
            continue
        for name in family(classes, t):
            if name in seen:
                continue
            seen.add(name)
            if any(method_of(funcs, name, n) is not None for n in names):
                return True
            work += classes[name].fields.values()
    return False
