import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.program import Func, ParamKind, Program, public
from typethon.middle.special import SPECIAL
from typethon.middle.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    FLOAT,
    INT,
    NONE,
    STR,
    BoxFnT,
    ClassT,
    DynT,
    EnumT,
    FnT,
    Mode,
    OpaqueT,
    TupleT,
    Type,
    components,
    made_of,
    show,
    temporal,
)

MIRRORED = (INT, BOOL)


def mirrored(t: Type) -> bool:
    return made_of(t, MIRRORED, TupleT)


REACHED = "a function or class Python reaches cannot take, return or hold"


TAKEN = "only a class instance passes as inout, as Python sees it change, for now"


def exported(prog: Program) -> list[Func]:
    if prog.exports is not None:
        return [prog.funcs[name] for name in prog.exports if name in prog.funcs]
    return [f for f in prog.funcs.values() if f.owner is None and offered(prog, f.name)]


def offered(prog: Program, name: str) -> bool:
    return public(name) and name in prog.written


def exported_names(prog: Program, names: list[str]) -> list[str]:
    if prog.exports is not None:
        return [name for name in prog.exports if name in names]
    return [name for name in names if offered(prog, name)]


def check_signature(func: Func) -> None:
    for p in func.params:
        if p.kind is ParamKind.KWARGS:
            raise error_at(
                func.node,
                Code.INVALID_EXPORT,
                f"`{func.name}` cannot be called from Python: `**{p.name}` is not bound by the module yet",
            )
        if p.only and not (func.receiver and p is func.params[0]):
            raise error_at(
                func.node,
                Code.INVALID_EXPORT,
                f"`{func.name}` cannot be called from Python: `{p.name}` is positional-only, "
                "and the module binds each argument by name as well",
            )
        if p.mode == Mode.INOUT and not isinstance(p.type, ClassT):
            what = f"inout {show(p.type)}"
            raise error_at(
                func.node,
                Code.INVALID_EXPORT,
                f"`{func.name}` cannot be called from Python: `{p.name}` is {what}; {TAKEN}",
            )


def check_special(prog: Program, t: ClassT) -> None:
    found = [f for f in prog.funcs.values() if f.owner == t.name and f.name.rpartition(".")[2] in SPECIAL]
    if found:
        raise error_at(
            found[0].node,
            Code.INVALID_EXPORT,
            f"`{t.name}` crosses into Python, and Python would not call its special method `{found[0].node.name}`",
            help_only("keep the class inside the module, or write the method under a name Python calls"),
        )


def field_types(prog: Program, classes: list[ClassT]) -> list[Type]:
    return [ft for t in classes for ft in prog.classes[t.name].fields.values()]


def methods(prog: Program, t: ClassT) -> list[Func]:
    return [f for f in prog.funcs.values() if f.owner == t.name and public(f.name)]


def constant_default(e: ast.expr) -> bool:
    return isinstance(e, ast.Constant) or (isinstance(e, ast.Tuple) and all(map(constant_default, e.elts)))


def holds_temporal(t: Type) -> bool:
    return temporal(t) or any(holds_temporal(c) for c in components(t))


def temporal_error(node: ast.AST, what: str) -> CompileError:
    return error_at(
        node,
        Code.INVALID_EXPORT,
        f"{what} holds a date or time, and Python cannot take or return one in an extension module yet",
        help_only("pass an ISO 8601 `str` across, and read it with `fromisoformat` inside"),
    )


def reject_typed(prog: Program, t: ClassT) -> None:
    if prog.classes[t.name].typed:
        raise error_at(
            prog.classes[t.name].node,
            Code.INVALID_EXPORT,
            f"`{t.name}` is a TypedDict, which Python would get as a class and not as a dict",
            help_only("keep it inside the module and pass the values it holds across"),
        )


def reject_temporal_fields(prog: Program, t: ClassT) -> None:
    if any(holds_temporal(ft) for ft in prog.classes[t.name].fields.values()):
        raise temporal_error(prog.classes[t.name].node, f"`{t.name}`")


def signature_types(funcs: list[Func]) -> list[Type]:
    for f in funcs:
        if any(holds_temporal(t) for t in [*(p.type for p in f.params), f.ret]):
            raise temporal_error(f.node, f"`{f.name}`")
        lent = next((p.name for p in f.params if isinstance(p.type, FnT | BoxFnT)), None)
        if lent is not None:
            raise error_at(
                f.node,
                Code.INVALID_EXPORT,
                f"`{f.name}` takes the function `{lent}`, and Python cannot pass one into an extension module yet",
                KEPT_INSIDE,
            )
        built = next((p.name for p in f.params if p.default is not None and not constant_default(p.default)), None)
        if built is not None:
            raise error_at(
                f.node,
                Code.INVALID_EXPORT,
                f"`{f.name}` builds the default of `{built}` at each call, and Python cannot call one that does yet",
                help_only("give it a constant default, or leave it out of `__all__`"),
            )
        if f.generator or f.coroutine:
            kind = "a generator" if f.generator else "a coroutine"
            raise error_at(
                f.node,
                Code.INVALID_EXPORT,
                f"`{f.name}` is {kind}, and Python cannot call one in an extension module yet",
                help_only("give Python a plain function that returns the result, or leave this one out of `__all__`"),
            )
    return [*(p.type for f in funcs for p in f.params), *(f.ret for f in funcs if f.ret != NONE)]


def initializer(prog: Program, t: ClassT) -> Func | None:
    return prog.funcs.get(f"{t.name}.__init__")


def constructed_by(prog: Program, t: ClassT) -> list[Func]:
    init = initializer(prog, t)
    return [*methods(prog, t), *([init] if init else [])]


def check_library(t: Type, node: ast.AST) -> None:
    if isinstance(t, OpaqueT):
        raise error_at(
            node,
            Code.INVALID_EXPORT,
            f"`{show(t)}` is a type from the standard library, and {REACHED} one yet",
            help_only(f"pass its text as a `str` across, and build the {show(t)} with `{show(t)}(text)` inside"),
        )


def crossing_roots(prog: Program, funcs: list[Func]) -> list[tuple[Type, ast.AST]]:
    return [
        *((t, funcs[0].node) for t in signature_types(funcs)),
        *((ClassT(name), prog.classes[name].node) for name in exported_names(prog, prog.class_order)),
    ]


KEPT_INSIDE = help_only("call it from a function of the module, or leave it out of `__all__`")


def reject_exception_value(t: Type, node: ast.AST) -> None:
    if t == EXCEPTION:
        raise error_at(
            node,
            Code.INVALID_EXPORT,
            f"an exception is a value only inside the module, and {REACHED} one yet",
            help_only("raise it, or pass its `str(e)` across"),
        )


def reject_dataclass_options(prog: Program, t: Type) -> None:
    if not isinstance(t, ClassT):
        return
    cls = prog.classes[t.name]
    if cls.dataclass and (not cls.eq or cls.uncompared or cls.unshown):
        raise error_at(
            cls.node,
            Code.INVALID_EXPORT,
            f"`{t.name}` leaves out `eq`, `compare=False` or `repr=False`, and {REACHED} one yet",
            help_only("export a dataclass that compares and shows every field"),
        )


def reject_function_value(t: Type, node: ast.AST) -> None:
    if isinstance(t, FnT | BoxFnT):
        raise error_at(
            node,
            Code.INVALID_EXPORT,
            f"{show(t)} is a function value, and {REACHED} one yet",
            KEPT_INSIDE,
        )


def crossing(prog: Program, funcs: list[Func]) -> list[Type]:
    seen: list[Type] = []
    entered: set[Type] = set()

    def visit(t: Type, node: ast.AST) -> None:
        check_library(t, node)
        reject_function_value(t, node)
        reject_exception_value(t, node)
        reject_dataclass_options(prog, t)
        if t in entered:
            return
        if isinstance(t, DynT) or (isinstance(t, ClassT) and "[" in t.name):
            held = "has subclasses" if isinstance(t, DynT) else "is a copy of a generic class"
            what = "an object that may be any of them" if isinstance(t, DynT) else "one"
            raise error_at(
                prog.classes[t.name].node,
                Code.INVALID_EXPORT,
                f"`{t.name}` {held}, and {REACHED} {what} yet",
                help_only("list in `__all__` only the functions and classes that do not"),
            )
        if isinstance(t, EnumT):
            raise error_at(
                prog.enums[t.name].node,
                Code.INVALID_EXPORT,
                f"`{t.name}` is an enum, and {REACHED} one yet",
                help_only("pass its `value` across, and build the member with `" + t.name + "(value)` inside"),
            )
        entered.add(t)
        parts = components(t)
        if isinstance(t, ClassT) and prog.classes[t.name].abstract:
            raise error_at(
                prog.classes[t.name].node,
                Code.INVALID_EXPORT,
                f"`{t.name}` is abstract, and Python could build one",
                help_only("list in `__all__` only the classes that implement every abstract method"),
            )
        if isinstance(t, ClassT):
            reject_typed(prog, t)
            reject_temporal_fields(prog, t)
            parts = [*prog.classes[t.name].fields.values(), *signature_types(constructed_by(prog, t))]
        for part in parts:
            visit(part, node)
        if t not in FROM_PYTHON:
            seen.append(t)

    for t, node in crossing_roots(prog, funcs):
        visit(t, node)
    return seen


FROM_PYTHON: dict[Type, str] = {
    INT: "tt_py_int",
    FLOAT: "tt_py_float",
    BOOL: "tt_py_bool",
    STR: "tt_py_str",
    BYTES: "tt_py_bytes",
}
