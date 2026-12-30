import ast
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from typethon.middle.function_names import WRITTEN_IN
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import Class, Func, Program
from typethon.middle.types import (
    BFILE,
    BOOL,
    BYTES,
    COPY_RAISES,
    EXCEPTION,
    FILE,
    FLOAT,
    INT,
    NEVER,
    NONE,
    STR,
    ClassRules,
    ClassT,
    DynT,
    EnumT,
    NamedT,
    TaskT,
    Type,
    components,
)

NOTES = "__notes__"
HAS_NOTES = "$noted"


@dataclass(frozen=True)
class Special:
    params: int | None
    result: Type | None
    same_class: bool = False
    takes: Type | None = None


UPDATING: dict[type[ast.operator], str] = {
    ast.Add: "__iadd__",
    ast.Sub: "__isub__",
    ast.Mult: "__imul__",
    ast.BitAnd: "__iand__",
    ast.BitOr: "__ior__",
    ast.BitXor: "__ixor__",
    ast.Div: "__itruediv__",
    ast.FloorDiv: "__ifloordiv__",
    ast.Mod: "__imod__",
    ast.Pow: "__ipow__",
    ast.MatMult: "__imatmul__",
    ast.LShift: "__ilshift__",
    ast.RShift: "__irshift__",
}
FORMAT = "__format__"
BACKWARD = "__reversed__"
SPECIAL: dict[str, Special] = {
    "__str__": Special(0, STR),
    "__repr__": Special(0, STR),
    FORMAT: Special(1, STR, takes=STR),
    "__len__": Special(0, INT),
    "__bool__": Special(0, BOOL),
    "__eq__": Special(1, BOOL, same_class=True),
    "__ne__": Special(1, BOOL, same_class=True),
    "__lt__": Special(1, BOOL, same_class=True),
    "__le__": Special(1, BOOL, same_class=True),
    "__gt__": Special(1, BOOL, same_class=True),
    "__ge__": Special(1, BOOL, same_class=True),
    "__contains__": Special(1, BOOL),
    "__getitem__": Special(1, None),
    "__iter__": Special(0, None),
    BACKWARD: Special(0, None),
    "__next__": Special(0, None),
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
    "__bytes__": Special(0, BYTES),
    "__float__": Special(0, FLOAT),
    "__round__": Special(None, None),
    "__floor__": Special(0, None),
    "__ceil__": Special(0, None),
    "__trunc__": Special(0, None),
    "__divmod__": Special(1, None),
    "__del__": Special(0, NONE),
    "__reduce__": Special(0, NEVER),
    "__replace__": Special(None, None),
    "__rand__": Special(1, None),
    "__ror__": Special(1, None),
    "__rxor__": Special(1, None),
    **dict.fromkeys(UPDATING.values(), Special(1, None)),
}

SLICING = {"__getitem__": "$getitem__", "__setitem__": "$setitem__", "__delitem__": "$delitem__"}
CHANGING = ("__call__", "__iter__", "__next__", "__getitem__", "__setitem__", "__delitem__", *UPDATING.values())
GENERATED = ("__repr__", "__eq__")
SHOWN_BY = ("__repr__", "__str__")
SHOWING = (Intrinsic.PRINT, Intrinsic.STR, Intrinsic.REPR)
MOVING = frozenset(
    {
        Intrinsic.LEN,
        Intrinsic.COUNTED,
        Intrinsic.NONEMPTY,
        Intrinsic.APPEND,
        Intrinsic.APPEND_LENT,
        Intrinsic.INSERT,
        Intrinsic.EXTEND,
        Intrinsic.POP,
        Intrinsic.POP_AT,
        Intrinsic.LIST_DEL,
        Intrinsic.LIST_DEL_SLICE,
        Intrinsic.LIST_SWAP,
        Intrinsic.REVERSE,
        Intrinsic.CLEAR,
    }
)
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
CONTAINED = ("__contains__",)
COMPARING: dict[type[ast.cmpop], tuple[str, ...]] = {
    ast.Eq: ("__eq__",),
    ast.NotEq: ("__ne__", "__eq__"),
    ast.Lt: ("__lt__", "__gt__"),
    ast.Gt: ("__lt__", "__gt__"),
    ast.LtE: ("__le__", "__ge__"),
    ast.GtE: ("__le__", "__ge__"),
    ast.In: CONTAINED,
    ast.NotIn: CONTAINED,
}
CONVERTED = ("abs", "int", "float", "bytes", "round", "floor", "ceil", "trunc", "divmod")
CONVERTING = {name: f"__{name}__" for name in CONVERTED}
ENTERING = ("__enter__", "__exit__")
RETURNS_SELF = "returns_self"
MANAGES = "manages"
DELEGATES = "delegates"
MADE_IN_ORDER = "made_in_order"
QUALIFIED = "qualified"
ITEMS = "__items__"
ARGS_TEXT, ARGS_FORM = "$args_text", "$args_form"
ARGS_HIDDEN = (ARGS_TEXT, ARGS_FORM)
ANY_ARGUMENTS = "any_arguments"
MADE_AGAIN = "made_again"
CALLS_AGAIN = "calls its `__init__` in CPython with the values of `args`, which are not the ones it takes"
EXTENDS = "extends"
CLASS_CONSTANT = "class_constant"
CLASS_ANNOTATED = "class_annotated"
ANSWERS_OTHERS = "answers_others"
SETTER = "$set_"
NOTED = "$noted_"


def method_of(funcs: dict[str, Func], cls: str, name: str) -> Func | None:
    return funcs.get(f"{cls}.{name}")


def shown_by_class(funcs: dict[str, Func], classes: dict[str, Class], cls: str, kind: str) -> bool:
    if kind == "str" and method_of(funcs, cls, "__str__") is not None:
        return True
    if classes[cls].thrown and kind != "eq":
        return True
    needed = {"str": "__repr__", "repr": "__repr__", "eq": "__eq__"}[kind]
    generated = classes[cls].by_fields and (kind != "eq" or classes[cls].eq)
    return generated or method_of(funcs, cls, needed) is not None


def shown_with(funcs: dict[str, Func], cls: str, kind: str) -> Func | None:
    own = method_of(funcs, cls, "__str__") if kind == "str" else None
    return own or method_of(funcs, cls, "__eq__" if kind == "eq" else "__repr__")


def generated_from_fields(funcs: dict[str, Func], cls: str, kind: str) -> bool:
    return shown_with(funcs, cls, kind) is None


def ancestry(classes: dict[str, Class], name: str) -> list[str]:
    chain = [name]
    while (base := classes[chain[-1]].base) is not None:
        chain.append(base)
    return [*chain, *sorted(classes[name].protocols)]


def nearest_dataclass(classes: Mapping[str, Class], name: str | None) -> Class | None:
    found = classes.get(name or "")
    while found is not None and not found.dataclass:
        found = classes.get(found.base or "")
    return found


def frozen_field(classes: Mapping[str, Class], name: str, field: str) -> bool:
    cls, above = classes[name], nearest_dataclass(classes, name)
    return cls.frozen and (cls.dataclass or above is None or field in above.fields)


def family(classes: dict[str, Class], t: ClassT | DynT) -> list[str]:
    if isinstance(t, ClassT):
        return [t.name]
    return [name for name in classes if t.name in ancestry(classes, name)]


def reached_types(classes: dict[str, Class], t: Type) -> Iterator[Type]:
    work, seen = [t], set()
    while work:
        t = work.pop()
        yield t
        work += components(t)
        if t == EXCEPTION:
            work += [ClassT(name) for name, c in classes.items() if c.thrown and name not in seen]
        for name in family(classes, t) if isinstance(t, ClassT | DynT) else []:
            if name not in seen and name in classes:
                seen.add(name)
                work += [ClassT(name), *classes[name].fields.values()]


def ended_types(classes: dict[str, Class], t: Type) -> Iterator[Type]:
    work, seen = [t], set[Type]()
    while work:
        for part in reached_types(classes, work.pop()):
            if part not in seen:
                seen.add(part)
                yield part
                work += [part.result, EXCEPTION] if isinstance(part, TaskT) else []


def reached_classes(classes: dict[str, Class], t: Type) -> list[str]:
    return list(dict.fromkeys(part.name for part in reached_types(classes, t) if isinstance(part, ClassT)))


def reaches_itself(classes: dict[str, Class], name: str) -> bool:
    return any(name in reached_classes(classes, t) for t in classes[name].fields.values())


def recurses(classes: dict[str, Class], t: Type) -> bool:
    return any(name in classes and reaches_itself(classes, name) for name in reached_classes(classes, t))


def runs_user_code(funcs: dict[str, Func], classes: dict[str, Class], t: Type, names: tuple[str, ...]) -> bool:
    return any(method_of(funcs, name, n) is not None for name in reached_classes(classes, t) for n in names)


def showing(prog: Program, t: Type) -> list[str]:
    parts = list(reached_types(prog.classes, t))
    lifted = [prog.texts[part.name] for part in parts if isinstance(part, EnumT | NamedT) and part.name in prog.texts]
    written = [f"{part.name}.{name}" for part in parts if isinstance(part, ClassT) for name in SHOWN_BY]
    return [*lifted, *(name for name in dict.fromkeys(written) if name in prog.funcs)]


def uncopied(funcs: dict[str, Func], classes: dict[str, Class], rules: Mapping[str, ClassRules], t: Type) -> str:
    parts = list(reached_types(classes, t))
    raises = any(part in (FILE, BFILE) or isinstance(part, TaskT) for part in parts)
    if raises or runs_user_code(funcs, classes, t, ("__reduce__",)):
        return COPY_RAISES
    held = [classes[part.name].node for part in parts if isinstance(part, ClassT) and part.name in classes]
    if EXCEPTION not in parts and any(vars(node).get(MADE_AGAIN) for node in held):
        return CALLS_AGAIN
    found = [rules.get(part.name.partition("[")[0]) for part in parts if isinstance(part, ClassT)]
    return next((r.uncopied for r in found if r is not None and r.uncopied), "")


def stands_in(cls: ast.ClassDef, path: str) -> None:
    vars(cls)[QUALIFIED] = path
    for item in cls.body:
        if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
            vars(item)[WRITTEN_IN] = path
