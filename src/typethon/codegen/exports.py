import ast
import importlib
import inspect
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import partial

from typethon.codegen.c_names import crossing_name
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.program import Class, Func, Param, Program, public
from typethon.middle.special import ANY_ARGUMENTS, ARGS_HIDDEN, ENTERING, SHOWN_BY, SPECIAL
from typethon.middle.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    FLOAT,
    INT,
    JSONV,
    NONE,
    STR,
    BoxFnT,
    ClassT,
    CoroT,
    DictT,
    DynT,
    EitherT,
    EnumT,
    FnT,
    IterT,
    ListT,
    Mode,
    NamedT,
    NewT,
    OpaqueT,
    PythonTwin,
    SetT,
    TaskT,
    TupleT,
    Type,
    components,
    held_function,
    immutable,
    made_of,
    show,
)
from typethon.syntax.calls import empty_table
from typethon.syntax.made_names import hidden

MIRRORED = (INT, BOOL)


def mirrored(t: Type) -> bool:
    return made_of(t, MIRRORED, TupleT)


IN_CLASS = "hold it in a class of the module and take `inout[...]` of that class"
REACHED = "a function or class Python reaches cannot take, return or hold"


def twin_of(t: Type) -> PythonTwin | None:
    if isinstance(t, NewT):
        return t.twin
    return t.rules.twin if isinstance(t, ClassT | OpaqueT) else None


def named_outside(text: str, types: Iterable[Type]) -> str:
    for t in types:
        twin = twin_of(t)
        if twin is not None:
            text = re.sub(rf"\b{(isinstance(t, EitherT) and t.covers) or show(t)}\b", twin.name, text)
        text = named_outside(text, components(held_function(t)))
    return text


def outside_name(t: Type) -> str:
    return named_outside(show(t), [t])


def function_given(t: Type) -> Type | None:
    if isinstance(t, FnT | BoxFnT):
        return t
    return next(filter(None, map(function_given, components(t))), None)


def changing(t: Type) -> bool:
    return t == JSONV or (not immutable(t) and not isinstance(t, FnT | BoxFnT))


def holds_changing(t: Type) -> bool:
    return t == JSONV or any(changing(part) or holds_changing(part) for part in components(t))


def reject_contracts(sig: FnT, node: ast.AST) -> None:
    if sig.changing:
        message = f"a function of Python only reads what the module gives it, so it cannot be {show(sig)}"
        raise error_at(node, Code.INVALID_EXPORT, message, KEPT_INSIDE)


def reject_function_given(types: Iterable[Type], node: ast.AST, what: str) -> None:
    found = next(filter(None, map(function_given, types)), None)
    if found is not None:
        raise error_at(
            node,
            Code.INVALID_EXPORT,
            f"{what} gives Python the function value {show(found)}, "
            "and Python cannot be given a function of the module yet",
            KEPT_INSIDE,
        )


def unwritable(t: Type) -> tuple[str, str] | None:
    twin = twin_of(t)
    if isinstance(t, ClassT) and (twin is None or twin.changes):
        return None
    if type(t) not in (ListT, DictT, SetT):
        return "a call from Python cannot give the caller's variable a new value", "return the new value"
    changing = next((show(part) for part in components(t) if not immutable(part)), None)
    if changing is None:
        return None
    return (
        f"writing it back would leave a copy in place of each {changing} the caller holds",
        f"return the changed value, or {IN_CLASS}",
    )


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
        if p.only and not (func.receiver and p is func.params[0]):
            raise error_at(
                func.node,
                Code.INVALID_EXPORT,
                f"`{func.name}` cannot be called from Python: `{p.name}` is positional-only, "
                "and the module binds each argument by name as well",
            )
    check_changed(func)


def outlived(func: Func, p: Param) -> tuple[str, str] | None:
    held = isinstance(p.type, ClassT) and twin_of(p.type) is None
    if p.mode != Mode.INOUT or held or not isinstance(func.ret, IterT):
        return None
    return (
        "the generator goes on after the call, when nothing writes it back",
        f"yield the changed value, or {IN_CLASS}",
    )


def check_changed(func: Func) -> None:
    for p in func.params:
        refused = unwritable(p.type) if p.mode == Mode.INOUT else None
        refused = refused or outlived(func, p)
        if refused is not None:
            why, advice = refused
            raise error_at(
                func.node,
                Code.INVALID_EXPORT,
                f"`{func.name}` cannot be called from Python: `{p.name}` is inout {show(p.type)}, and {why}",
                help_only(advice),
            )


def special_methods(prog: Program, t: ClassT) -> dict[str, Func]:
    own = {f.name.rpartition(".")[2]: f for f in prog.funcs.values() if f.owner == t.name}
    return {name: f for name, f in own.items() if name in SPECIAL or name in ENTERING}


def check_special(prog: Program, t: ClassT) -> None:
    found = special_methods(prog, t)
    if "__del__" in found:
        raise error_at(
            found["__del__"].node,
            Code.INVALID_EXPORT,
            f"`{t.name}` crosses into Python, which gets a copy of each object, and `__del__` would run for every copy",
            help_only(f"write `__enter__` and `__exit__` in place of `__del__`, or keep `{t.name}` inside the module"),
        )
    iterator = found.get("__iter__")
    if iterator is not None and type(iterator.ret) is not IterT:
        raise error_at(
            iterator.node,
            Code.INVALID_EXPORT,
            f"`{iterator.name}` returns {show(iterator.ret)}, and Python asks `__iter__` for an iterator",
            help_only("write it as a generator that yields each item"),
        )


def walked_items(prog: Program, t: ClassT) -> Type | None:
    held = prog.classes[t.name].fields[prog.walked[t.name]] if t.name in prog.walked else None
    return held.elem if isinstance(held, ListT) else None


def special_types(prog: Program, t: ClassT) -> list[Type]:
    check_special(prog, t)
    found = special_methods(prog, t)
    iterator = found.pop("__iter__", None)
    for func in found.values():
        check_signature(func)
    types = signature_types(list(found.values()))
    walked = walked_items(prog, t)
    made = iterator.ret.item if iterator is not None and isinstance(iterator.ret, IterT) else None
    items = [item for item in (walked or made,) if item is not None]
    require_crossing(items, prog.classes[t.name].node, f"`{t.name}`")
    reject_function_given(items, prog.classes[t.name].node, f"`{t.name}`")
    return [*types, *items]


def field_types(prog: Program, classes: list[ClassT]) -> list[Type]:
    return [ft for t in classes for ft in prog.classes[t.name].fields.values()]


def methods(prog: Program, t: ClassT) -> list[Func]:
    return [f for f in prog.funcs.values() if f.owner == t.name and public(f.name) and not f.lends]


def constant_default(e: ast.expr) -> bool:
    return (
        isinstance(e, ast.Constant)
        or empty_table(e)
        or (isinstance(e, ast.Tuple) and all(map(constant_default, e.elts)))
    )


def kept_outside(t: Type) -> tuple[str, str] | None:
    if isinstance(t, OpaqueT):
        return t.rules.outside
    return next(filter(None, map(kept_outside, components(held_function(t)))), None)


def require_crossing(types: Iterable[Type], node: ast.AST, what: str) -> None:
    kept = next(filter(None, map(kept_outside, types)), None)
    if kept is not None:
        held, advice = kept
        raise error_at(
            node,
            Code.INVALID_EXPORT,
            f"{what} holds {held}, and Python cannot take or return one in an extension module yet",
            help_only(advice),
        )


def held_type(t: ClassT, held: Type, node: ast.AST) -> list[Type]:
    require_crossing([held], node, f"`{t.name}`")
    reject_function_given([held], node, f"`{t.name}`")
    return [held]


def reject_typed(prog: Program, t: ClassT) -> None:
    if prog.classes[t.name].typed:
        raise error_at(
            prog.classes[t.name].node,
            Code.INVALID_EXPORT,
            f"`{t.name}` is a TypedDict, which Python would get as a class and not as a dict",
            help_only("keep it inside the module and pass the values it holds across"),
        )


def signature_types(funcs: list[Func]) -> list[Type]:
    for f in funcs:
        require_crossing([*(p.type for p in f.params), f.ret], f.node, f"`{f.name}`")
        given = [f.ret, *(p.type for p in f.params if p.mode is Mode.INOUT)]
        reject_function_given(given, f.node, f"`{f.name}`")
        built = next((p.name for p in f.params if p.default is not None and not constant_default(p.default)), None)
        if built is not None:
            raise error_at(
                f.node,
                Code.INVALID_EXPORT,
                f"`{f.name}` builds the default of `{built}` at each call, and Python cannot call one that does yet",
                help_only("give it a constant default, or leave it out of `__all__`"),
            )
        if f.coroutine:
            kind = "an async generator" if f.generator else "a coroutine"
            raise error_at(
                f.node,
                Code.INVALID_EXPORT,
                f"`{f.name}` is {kind}, and Python cannot call one in an extension module yet",
                help_only("give Python a plain function that returns the result, or leave this one out of `__all__`"),
            )
    given = [t for f in funcs for t in returned_types(f)]
    return [*(p.type for f in funcs for p in f.params), *(t for t in given if t != NONE)]


def returned_types(func: Func) -> list[Type]:
    return [func.ret.item, func.ret.result] if isinstance(func.ret, IterT) else [func.ret]


def initializer(prog: Program, t: ClassT) -> Func | None:
    return prog.funcs.get(f"{t.name}.__init__")


def written_params(init: Func) -> list[Param]:
    return [p for p in init.params if not hidden(p.name)]


def constructed_by(prog: Program, t: ClassT) -> list[Func]:
    init = initializer(prog, t)
    return [*methods(prog, t), *([init] if init else [])]


def crossing_roots(prog: Program, funcs: list[Func]) -> list[tuple[Type, ast.AST]]:
    held = [prog.classes[name] for name in exported_names(prog, prog.class_order)]
    return [
        *((t, funcs[0].node) for t in signature_types(funcs)),
        *((ClassT(cls.name), cls.node) for cls in held if not cls.thrown and not cls.protocol),
    ]


KEPT_INSIDE = help_only("call it from a function of the module, or leave it out of `__all__`")


def reject_exception_value(prog: Program, t: Type, node: ast.AST) -> None:
    if t == EXCEPTION or (isinstance(t, ClassT) and prog.classes[t.name].thrown):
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


def reject_running(t: Type, node: ast.AST) -> None:
    if isinstance(t, IterT | CoroT | TaskT):
        raise error_at(
            node,
            Code.INVALID_EXPORT,
            f"{show(t)} runs only inside the module, and {REACHED} one yet",
            help_only("pass a list of the items, or the finished result, across"),
        )


def shared_kind(prog: Program, t: Type) -> tuple[str, str] | None:
    if isinstance(t, DynT):
        held = "is a protocol" if prog.classes[t.name].protocol else "has subclasses"
        return held, "an object that may be any of them"
    return ("is a copy of a generic class", "one") if isinstance(t, ClassT) and "[" in t.name else None


def reject_library_class(prog: Program, t: Type, node: ast.AST) -> None:
    name = t.name.partition("[")[0] if isinstance(t, ClassT | DynT | NamedT) else ""
    if not name or twin_of(t) is not None or name in prog.written:
        return
    text = "keep it inside the module, and pass the text, the numbers or the list it stands for across"
    if isinstance(node, ast.ClassDef):
        text = f"start the name of the class with `_`, as `_{node.name}`, so that only the module uses it"
    held = f"`{prog.class_names.get(name, name)}` is a class of a library"
    raise error_at(node, Code.INVALID_EXPORT, f"{held}, and {REACHED} one yet", help_only(text))


def reject_shared_shape(prog: Program, t: Type) -> None:
    shared = shared_kind(prog, t)
    if shared is not None and isinstance(t, ClassT | DynT):
        held, what = shared
        raise error_at(
            prog.classes[t.name].node,
            Code.INVALID_EXPORT,
            f"`{t.name}` {held}, and {REACHED} {what} yet",
            help_only("list in `__all__` only the functions and classes that do not"),
        )
    if isinstance(t, NamedT) and t.name in prog.lifted_records:
        raise error_at(
            prog.lifted_records[t.name],
            Code.INVALID_EXPORT,
            f"`{t.name}` is a NamedTuple with methods, and Python would get one without them",
            help_only("use a `@dataclass` class for a value with methods"),
        )
    if isinstance(t, EnumT):
        raise error_at(
            prog.enums[t.name].node,
            Code.INVALID_EXPORT,
            f"`{t.name}` is an enum, and {REACHED} one yet",
            help_only("pass its `value` across, and build the member with `" + t.name + "(value)` inside"),
        )


def shown_fields(cls: Class) -> dict[str, Type]:
    return {name: ft for name, ft in cls.fields.items() if not hidden(name)}


def copied_fields(cls: Class) -> dict[str, Type] | None:
    return cls.fields if cls.dataclass or not any(map(hidden, cls.fields)) else None


def class_parts(prog: Program, t: ClassT) -> list[Type]:
    cls = prog.classes[t.name]
    if cls.abstract:
        raise error_at(
            cls.node,
            Code.INVALID_EXPORT,
            f"`{t.name}` is abstract, and Python could build one",
            help_only("list in `__all__` only the classes that implement every abstract method"),
        )
    reject_typed(prog, t)
    held = (copied_fields(cls) or shown_fields(cls)).values()
    require_crossing(held, cls.node, f"`{t.name}`")
    called = [*signature_types(constructed_by(prog, t)), *special_types(prog, t)]
    for func in methods(prog, t):
        check_signature(func)
    init = initializer(prog, t)
    if init is not None:
        check_changed(init)
    return [*held, *called]


@dataclass
class ThrownClass:
    type: ClassT
    fields: dict[str, Type]
    whole: bool
    init: Func | None = None
    methods: list[Func] = field(default_factory=list)
    kept_text: Func | None = None
    adopted: bool = False
    given: list[str] = field(default_factory=list)


def made_outside(prog: Program, name: str) -> tuple[str, str] | None:
    module, dot, own = prog.sources.get(name, "").rpartition(".")
    return (module, own) if dot else None


def constructor_names(module: str, name: str) -> list[str]:
    try:
        made = getattr(importlib.import_module(module), name)
        params = inspect.signature(made).parameters.values()
    except (AttributeError, ImportError, ValueError):
        return []
    return [p.name for p in params if p.default is p.empty and p.kind is p.POSITIONAL_OR_KEYWORD]


def given_fields(names: list[str], fields: list[str]) -> list[str]:
    if set(names) <= set(fields):
        return names
    return fields if len(names) == len(fields) else []


class Crossing:
    def __init__(self, prog: Program, funcs: list[Func]) -> None:
        self.prog = prog
        self.types: list[Type] = []
        self.entered: set[str] = set()
        for t, node in crossing_roots(prog, funcs):
            self.visit(t, node)
        for name in exported_names(prog, list(prog.records)):
            reject_shared_shape(prog, prog.records[name][0])
        public = exported_names(prog, list(prog.exceptions))
        found = [name for name in prog.exceptions if name in prog.classes and prog.classes[name].thrown]
        self.thrown = {name: self.exception(ClassT(name), name in public) for name in found}

    @property
    def classes(self) -> list[ClassT]:
        return [t for t in self.types if isinstance(t, ClassT) and twin_of(t) is None]

    @property
    def twins(self) -> list[tuple[Type, PythonTwin]]:
        return [(t, twin) for t in self.types if (twin := twin_of(t)) is not None]

    def visit(self, t: Type, node: ast.AST) -> None:
        reject_running(t, node)
        if isinstance(t, FnT | BoxFnT):
            reject_contracts(t.sig if isinstance(t, BoxFnT) else t, node)
            reject_function_given(components(held_function(t))[:-1], node, show(t))
        reject_exception_value(self.prog, t, node)
        reject_dataclass_options(self.prog, t)
        if crossing_name(t) in self.entered:
            return
        reject_library_class(self.prog, t, node)
        reject_shared_shape(self.prog, t)
        self.entered.add(crossing_name(t))
        for part in self.parts(t):
            self.visit(part, node)
        if t not in FROM_PYTHON or twin_of(t) is not None:
            self.types.append(t)

    def parts(self, t: Type) -> list[Type]:
        if twin_of(t) is not None:
            return []
        if isinstance(t, ClassT):
            return class_parts(self.prog, t)
        return [part for part in components(held_function(t)) if part != NONE]

    def crosses(self, types: Callable[[], list[Type]], node: ast.AST, required: bool) -> bool:
        entered, known = set(self.entered), len(self.types)
        try:
            for t in types():
                self.visit(t, node)
        except CompileError:
            if required:
                raise
            self.entered = entered
            del self.types[known:]
            return False
        return True

    def exception(self, t: ClassT, public: bool) -> ThrownClass:
        cls = self.prog.classes[t.name]
        kept = {name: ft for name, ft in cls.fields.items() if name not in ARGS_HIDDEN}
        given = {name: ft for name, ft in kept.items() if not hidden(name)}
        held = {name: partial(held_type, t, ft, cls.node) for name, ft in given.items()}
        fields = {name: ft for name, ft in given.items() if self.crosses(held[name], cls.node, public)}
        found = ThrownClass(t, fields, len(fields) == len(kept))
        source = made_outside(self.prog, t.name)
        if source is not None:
            names = constructor_names(*source)
            found.adopted, found.given = True, given_fields(names, list(fields))
        if not found.whole:
            found.kept_text = self.prog.funcs.get(f"{t.name}.__str__")
            return found
        init = initializer(self.prog, t)
        if public and init is not None and ANY_ARGUMENTS not in vars(init.node):
            self.crosses(partial(self.called, init), init.node, True)
            found.init = init
        if public:
            check_special(self.prog, t)
        calls = self.calls(t, public)
        found.methods = [f for f in calls if self.crosses(partial(self.called, f), f.node, public)]
        return found

    def calls(self, t: ClassT, public: bool) -> list[Func]:
        own = {f.name.rpartition(".")[2]: f for f in methods(self.prog, t)}
        own |= special_methods(self.prog, t)
        if public:
            return list(own.values())
        base = methods(self.prog, ClassT(self.prog.exceptions[t.name]))
        overridden = {*SHOWN_BY, *(f.name.rpartition(".")[2] for f in base)}
        return [f for name, f in own.items() if name in overridden]

    def called(self, func: Func) -> list[Type]:
        check_signature(func)
        types = signature_types([func])
        return types[:-1] if func.name.endswith(".__init__") else types[int(func.receiver) :]


FROM_PYTHON: dict[Type, str] = {
    INT: "tt_py_int",
    FLOAT: "tt_py_float",
    BOOL: "tt_py_bool",
    STR: "tt_py_str",
    BYTES: "tt_py_bytes",
}
