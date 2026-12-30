import ast
import importlib
import inspect
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field, replace
from functools import partial

from typethon.codegen.c_names import crossing_name
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostics,
    Fix,
    error_at,
    help_only,
    replaced,
)
from typethon.middle.callables import gives_future
from typethon.middle.function_names import MEANT, for_python, public, python_method
from typethon.middle.program import Class, Func, Param, Program
from typethon.middle.special import (
    ANSWERS_OTHERS,
    ANY_ARGUMENTS,
    ARGS_HIDDEN,
    ENTERING,
    SETTER,
    SHOWN_BY,
    SPECIAL,
    frozen_field,
)
from typethon.middle.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    FLOAT,
    INT,
    JSONV,
    NONE,
    OUTSIDE,
    STR,
    AsyncIterT,
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    DictT,
    DynT,
    EitherT,
    EnumT,
    FnT,
    FrozenSetT,
    IterT,
    ListT,
    Mode,
    NamedT,
    NewT,
    OpaqueT,
    OptT,
    PythonTwin,
    SetT,
    TaskT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    held_function,
    immutable,
    made_of,
    member_for,
    refinements,
    show,
)
from typethon.syntax.calls import called_name, empty_display, empty_set, frozen_items
from typethon.syntax.expressions import blank, is_none
from typethon.syntax.made_names import hidden
from typethon.syntax.walk import Transformer, copied

MIRRORED = (INT, BOOL)
WRITTEN: dict[type, str] = {ast.Tuple: "tuple", ast.List: "list", ast.Dict: "dict"}


def mirrored(t: Type) -> bool:
    return made_of(t, MIRRORED, TupleT)


IN_CLASS = "hold it in a class of the module and take `inout[...]` of that class"
REACHED = "a function or class Python reaches cannot take, return or hold"


def twin_of(t: Type) -> PythonTwin | None:
    if isinstance(t, NewT):
        return t.twin
    return t.rules.twin if isinstance(t, ClassT | OpaqueT) else None


def twins_of(types: Iterable[Type]) -> list[tuple[Type, PythonTwin]]:
    return [(t, twin) for t in types if (twin := twin_of(t)) is not None]


def named_outside(text: str, types: Iterable[Type]) -> str:
    for t in types:
        twin = twin_of(t)
        if twin is not None:
            text = re.sub(rf"\b{(isinstance(t, EitherT) and t.covers) or show(t)}\b", twin.name, text)
        text = named_outside(text, components(held_function(t)))
    return text


def outside_name(t: Type) -> str:
    return named_outside(show(t), [t])


def functions_in(t: Type) -> list[FnT]:
    own = [t.sig if isinstance(t, BoxFnT) else t] if isinstance(t, FnT | BoxFnT) else []
    return [*own, *(sig for part in components(t) for sig in functions_in(part))]


def given_types(f: Func) -> list[Type]:
    return [f.ret, *(p.type for p in f.params if p.mode is Mode.INOUT)]


def changing(t: Type) -> bool:
    return t == JSONV or (not immutable(t) and not isinstance(t, FnT | BoxFnT))


def told_apart(t: Type) -> bool:
    if isinstance(t, OptT | TupleT | UnionT):
        return any(map(told_apart, components(t)))
    return changing(t)


def holds_changing(t: Type) -> bool:
    return t == JSONV or any(changing(part) or holds_changing(part) for part in components(t))


def reject_contracts(sig: FnT, node: ast.AST) -> None:
    if sig.changing:
        message = f"a function of Python only reads what the module gives it, so it cannot be {show(sig)}"
        raise error_at(node, Code.INVALID_EXPORT, message, KEPT_INSIDE)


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


def reject_other_answers(t: ClassT, found: dict[str, Func]) -> None:
    for f in found.values():
        written = vars(f.node).get(ANSWERS_OTHERS)
        if written is None:
            continue
        text = "return NotImplemented"
        advice = f"write `{text}` for an object of another class"
        edits = (replaced(written, text),) if isinstance(written, ast.Raise) else ()
        raise error_at(
            written,
            Code.INVALID_EXPORT,
            f"Python may compare a `{t.name}` with any object, and this does not run for one of another class, as the "
            "module answers `NotImplemented` for it",
            Fix(advice, Applicability.UNSAFE, edits) if edits else help_only(advice),
        )


def check_special(prog: Program, t: ClassT) -> None:
    found = special_methods(prog, t)
    reject_other_answers(t, found)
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


def iterated_types(prog: Program, t: ClassT) -> list[Type]:
    iterator = special_methods(prog, t).get("__iter__")
    walked = walked_items(prog, t)
    made = iterator.ret.item if iterator is not None and isinstance(iterator.ret, IterT) else None
    items = [item for item in (walked or made,) if item is not None]
    require_crossing(items, prog.classes[t.name].node, f"`{t.name}`")
    return items


def field_types(prog: Program, classes: list[ClassT]) -> list[Type]:
    return [ft for t in classes for ft in prog.classes[t.name].fields.values()]


def methods(prog: Program, t: ClassT) -> list[Func]:
    owned = [f for f in prog.funcs.values() if f.owner == t.name and not f.lends]
    given = [f for f in owned if for_python(f.name)]
    replaced = {python_method(f.name) for f in given}
    return [f for f in owned if public(f.name) and python_method(f.name) not in replaced] + given


def setters(prog: Program, t: ClassT) -> dict[str, Func]:
    head, kept = f"{t.name}.{SETTER}", prog.classes[t.name].read_only
    named = {name.removeprefix(head): f for name, f in prog.funcs.items() if name.startswith(head)}
    return {name: f for name, f in named.items() if name not in kept and not frozen_field(prog.classes, t.name, name)}


class PlainValues(Transformer):
    def __init__(self, types: Iterable[Type]) -> None:
        self.new_types = {r.label for t in types for r in refinements(t) if isinstance(r, NewT)}

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        return node.args[0] if called_name(node) in self.new_types else node


KEPT = "kept_type"


def plain_value(e: ast.expr, types: Iterable[Type]) -> ast.expr:
    return PlainValues(types).visit(copied(e))


def note_kept_defaults(prog: Program, values: Mapping[str, Type]) -> None:
    given = [p.default for f in prog.funcs.values() for p in f.params]
    for default in [*given, *(e for cls in prog.classes.values() for e in cls.defaults.values())]:
        if isinstance(default, ast.Name) and default.id in values:
            vars(default)[KEPT] = values[default.id]


def kept_default(e: ast.expr) -> Type | None:
    return vars(e).get(KEPT)


def given_default(p: Param) -> ast.expr | None:
    if p.default is not None and kept_default(p.default) is not None:
        return p.default
    return p.default and plain_value(p.default, [p.type])


def written_class(value: ast.expr) -> str:
    if isinstance(value, ast.Constant):
        return type(value.value).__name__
    return WRITTEN.get(type(value)) or called_name(value) or "set"


def json_default(e: ast.expr) -> bool:
    if isinstance(e, ast.Constant):
        return not isinstance(e.value, bytes)
    return isinstance(e, ast.List | ast.Dict) and blank(e)


def constant_items(t: Type, e: ast.Tuple) -> bool:
    held = member_for("tuple", t)
    assert held is not None
    kinds = [held.elem] * len(e.elts) if isinstance(held, VarTupleT) else components(held)
    return all(map(constant_default, kinds, e.elts))


def holds_kept(t: Type, kept: Type) -> bool:
    if t == kept:
        return True
    return holds_kept(t.inner, kept) if isinstance(t, OptT) else isinstance(t, UnionT) and kept in t.members


def constant_default(t: Type, e: ast.expr) -> bool:
    if t == JSONV:
        return json_default(e)
    kept = kept_default(e)
    if kept is not None:
        return immutable(t) and holds_kept(t, kept)
    if not is_none(e) and member_for(written_class(e), t) is None:
        return False
    empty = empty_display(e) or empty_set(e)
    held, items = member_for("frozenset", t), frozen_items(e)
    if items is not None:
        return isinstance(held, FrozenSetT) and all(constant_default(held.elem, item) for item in items)
    return isinstance(e, ast.Constant) or empty or (isinstance(e, ast.Tuple) and constant_items(t, e))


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
    return [held]


def reject_typed(prog: Program, t: ClassT) -> None:
    if prog.classes[t.name].typed:
        raise error_at(
            prog.classes[t.name].node,
            Code.INVALID_EXPORT,
            f"`{t.name}` is a TypedDict, which Python would get as a class and not as a dict",
            help_only("keep it inside the module and pass the values it holds across"),
        )


def require_awaitable(f: Func) -> None:
    changed = next((p.name for p in f.params if p.mode is Mode.INOUT), None)
    if isinstance(f.ret, AsyncIterT):
        message = f"`{f.name}` is an async generator, and Python cannot call one in an extension module yet"
        advice = "give Python an `async def` that returns the values as a list"
    elif changed is not None:
        message = f"`{f.name}` is a coroutine that changes `{changed}`, and Python may use it while the coroutine waits"
        advice = "return the changed value instead"
    else:
        return
    raise error_at(f.node, Code.INVALID_EXPORT, message, help_only(f"{advice}, or start its name with `_`"))


def signature_types(f: Func) -> list[Type]:
    require_crossing([*(p.type for p in f.params), f.ret], f.node, f"`{f.name}`")
    defaults = [(p, given_default(p)) for p in f.params]
    built = next((p.name for p, e in defaults if e is not None and not constant_default(p.type, e)), None)
    if built is not None:
        raise error_at(
            f.node,
            Code.INVALID_EXPORT,
            f"`{f.name}` builds the default of `{built}` at each call, and Python cannot call one that does yet",
            help_only("give it a constant default, or leave it out of `__all__`"),
        )
    if f.coroutine or isinstance(f.ret, AsyncIterT):
        require_awaitable(f)
    return [*(p.type for p in f.params), *(t for t in returned_types(f) if t != NONE)]


def returned_types(func: Func) -> list[Type]:
    return [func.ret.item, func.ret.result] if isinstance(func.ret, IterT) else [func.returned]


def initializer(prog: Program, t: ClassT) -> Func | None:
    return prog.funcs.get(f"{t.name}.__init__")


def written_params(init: Func) -> list[Param]:
    return [p for p in init.params if not hidden(p.name)]


def signature(func: Func) -> list[Type]:
    check_signature(func)
    return signature_types(func)


def constructed_by(prog: Program, t: ClassT) -> list[Func]:
    init = initializer(prog, t)
    return [*methods(prog, t), *([init] if init else [])]


RAISED = OptT(EXCEPTION)
KEPT_INSIDE = help_only("call it from a function of the module, or leave it out of `__all__`")


def reject_exception_value(prog: Program, t: Type, node: ast.AST) -> None:
    if t in (EXCEPTION, RAISED) or (isinstance(t, ClassT) and prog.classes[t.name].thrown):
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
    if cls.dataclass and (not cls.eq or cls.uncompared.intersection(shown_fields(cls)) or cls.unshown):
        raise error_at(
            cls.node,
            Code.INVALID_EXPORT,
            f"`{t.name}` leaves out `eq`, `compare=False` or `repr=False`, and {REACHED} one yet",
            help_only("export a dataclass that compares and shows every field"),
        )


def awaited_parts(t: Type) -> list[Type]:
    *params, ret = components(held_function(t))
    assert isinstance(ret, CoroT)
    return [part for part in (*params, ret.result) if part != NONE]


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


def held_types(prog: Program, t: ClassT) -> list[Type]:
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
    check_special(prog, t)
    return [*held, *iterated_types(prog, t)]


def called_by(prog: Program, t: ClassT) -> list[Func]:
    special = [f for name, f in special_methods(prog, t).items() if name != "__iter__"]
    return [*constructed_by(prog, t), *special, *setters(prog, t).values()]


@dataclass
class ThrownClass:
    type: ClassT
    fields: dict[str, Type]
    whole: bool
    init: Func | None = None
    methods: list[Func] = field(default_factory=list)
    setters: dict[str, Func] = field(default_factory=dict)
    kept_text: Func | None = None
    adopted: bool = False
    given: list[str] = field(default_factory=list)
    made: dict[str, Type] = field(default_factory=dict)
    maker: bool = False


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


def uncaptured(func: Func) -> Func:
    return replace(func, params=[p for p in func.params if not p.captured])


class Crossing:
    def __init__(
        self,
        prog: Program,
        funcs: list[Func],
        errors: Diagnostics | None = None,
        closures: Sequence[ClosureT] = (),
    ) -> None:
        self.prog, self.errors = prog, errors
        self.given: set[FnT] = set()
        self.shown: list[ClosureT] = []
        self.meant: dict[str, Func] = {}
        self.types: list[Type] = []
        self.entered: set[str] = set()
        self.thrown: dict[str, ThrownClass] = {}
        self.makers: dict[ClassT, Func] = {}
        for func in funcs:
            with self.apart():
                self.visit_all(self.passed(func), func.node)
        for cls in map(prog.classes.__getitem__, exported_names(prog, prog.class_order)):
            if not cls.thrown and not cls.protocol:
                with self.apart():
                    self.visit(ClassT(cls.name), cls.node)
        for name in exported_names(prog, list(prog.records)):
            with self.apart():
                reject_shared_shape(prog, prog.records[name][0])
        for t, node in prog.crossed.items():
            with self.apart():
                self.give([t])
                self.visit_all(awaited_parts(t) if gives_future(t) else [t], node)
                self.types += [held_function(t)] if gives_future(t) else []
        public = exported_names(prog, list(prog.exceptions))
        for name in prog.exceptions:
            if name in prog.classes and prog.classes[name].thrown:
                with self.apart():
                    self.thrown[name] = self.exception(ClassT(name), name in public)
        self.show_functions(closures)

    def show_functions(self, closures: Sequence[ClosureT]) -> None:
        while left := [t for t in closures if t.sig in self.given and t not in self.shown]:
            self.shown += left
            for t in left:
                func, meant = self.prog.funcs[t.func], self.meant_by(t)
                with self.apart():
                    self.visit_all(self.passed(uncaptured(func)), func.node)
                if meant is not None and self.crosses(partial(self.passed, meant), meant.node, False):
                    self.meant[t.func] = meant

    def meant_by(self, t: ClosureT) -> Func | None:
        func = self.prog.funcs.get(vars(self.prog.funcs[t.func].node).get(MEANT, ""))
        return func and uncaptured(func)

    def give(self, types: Iterable[Type]) -> None:
        self.given |= {sig for t in types for sig in functions_in(t)}

    def passed(self, func: Func) -> list[Type]:
        types = signature(func)
        self.give(given_types(func))
        if func.name.endswith(".__exit__") and RAISED in types:
            types.remove(RAISED)
            self.types += [] if RAISED in self.types else [RAISED]
        return types

    def apart(self) -> AbstractContextManager[None]:
        return nullcontext() if self.errors is None else self.errors.within()

    def visit_all(self, types: list[Type], node: ast.AST) -> None:
        for t in types:
            self.visit(t, node)

    @property
    def classes(self) -> list[ClassT]:
        return [t for t in self.types if isinstance(t, ClassT) and twin_of(t) is None]

    @property
    def twins(self) -> list[tuple[Type, PythonTwin]]:
        return twins_of(self.types)

    def visit(self, t: Type, node: ast.AST) -> None:
        reject_running(t, node)
        if isinstance(t, FnT | BoxFnT):
            reject_contracts(t.sig if isinstance(t, BoxFnT) else t, node)
            self.give(components(held_function(t))[:-1])
        reject_exception_value(self.prog, t, node)
        reject_dataclass_options(self.prog, t)
        if crossing_name(t) in self.entered:
            return
        reject_library_class(self.prog, t, node)
        reject_shared_shape(self.prog, t)
        self.entered.add(crossing_name(t))
        self.visit_all(self.parts(t), node)
        if t not in FROM_PYTHON or twin_of(t) is not None:
            self.types.append(t)

    def parts(self, t: Type) -> list[Type]:
        if twin_of(t) is not None:
            return []
        if isinstance(t, ClassT):
            held = held_types(self.prog, t)
            self.give(held)
            return [*held, *(part for f in called_by(self.prog, t) for part in self.signed(f))]
        return [part for part in components(held_function(t)) if part != NONE]

    def signed(self, func: Func) -> list[Type]:
        with self.apart():
            if not func.name.endswith(".__init__"):
                return self.passed(func)
            check_changed(func)
            return signature_types(func)
        return []

    def crosses(self, types: Callable[[], list[Type]], node: ast.AST, required: bool) -> bool:
        entered, known, errors = set(self.entered), len(self.types), self.errors
        self.errors = errors if required else None
        try:
            self.visit_all(types(), node)
        except CompileError:
            if required:
                raise
            self.entered = entered
            del self.types[known:]
            return False
        finally:
            self.errors = errors
        return True

    def exception(self, t: ClassT, public: bool) -> ThrownClass:
        cls = self.prog.classes[t.name]
        kept = {name: ft for name, ft in cls.fields.items() if name not in ARGS_HIDDEN}
        given = {name: ft for name, ft in kept.items() if not hidden(name)}
        held = {name: partial(held_type, t, ft, cls.node) for name, ft in given.items()}
        fields = {name: ft for name, ft in given.items() if self.crosses(held[name], cls.node, public)}
        self.give(fields.values())
        found = ThrownClass(t, fields, len(fields) == len(kept))
        found.maker = self.makes(t)
        found.made = {name: ft for name, ft in given.items() if name not in fields and self.makes(ft)}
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
        assigned = setters(self.prog, t) if public else {}
        found.setters = {name: f for name, f in assigned.items() if self.crosses(partial(self.called, f), f.node, True)}
        return found

    def makes(self, t: Type) -> bool:
        kind = t.inner if isinstance(t, OptT) else t
        maker = self.prog.funcs.get(f"{kind.name}.{OUTSIDE}") if isinstance(kind, ClassT) else None
        if not isinstance(kind, ClassT) or maker is None or not self.prog.class_rules[kind.name].outside:
            return False
        self.makers[kind] = maker
        self.visit(maker.ret, maker.node)
        return True

    def calls(self, t: ClassT, public: bool) -> list[Func]:
        own = {python_method(f.name): f for f in methods(self.prog, t)}
        own |= special_methods(self.prog, t)
        if public:
            return list(own.values())
        base = methods(self.prog, ClassT(self.prog.exceptions[t.name]))
        overridden = {*SHOWN_BY, *(python_method(f.name) for f in base)}
        return [f for name, f in own.items() if name in overridden]

    def called(self, func: Func) -> list[Type]:
        types = self.passed(func)
        return types[:-1] if func.name.endswith(".__init__") else types[int(func.receiver) :]


FROM_PYTHON: dict[Type, str] = {
    INT: "tt_py_int",
    FLOAT: "tt_py_float",
    BOOL: "tt_py_bool",
    STR: "tt_py_str",
    BYTES: "tt_py_bytes",
    EXCEPTION: "tt_py_exception",
}
