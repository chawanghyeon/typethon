import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Note, error_at, error_in, help_only, span_of
from typethon.lowering.inherit import Copies
from typethon.middle.program import UNFINISHED, CallTarget, Func, InstanceOf
from typethon.middle.special import family, shown_by_class
from typethon.middle.types import (
    BOOL,
    BUILTIN_CLASSES,
    NONE,
    STR,
    BoxFnT,
    ClassT,
    ClosureT,
    DynT,
    FnT,
    Mode,
    OptT,
    Type,
    UnionT,
    present,
    runtime_class,
    runtime_lineage,
    show,
    union_member,
)
from typethon.syntax.astutil import named, source_text
from typethon.typeck.context import CheckContext, Narrowed
from typethon.typeck.narrow import narrowed_to, possible

STANDS_IN = "a subclass object stands in for its base only with each of the base's fields at the same type"


def recast(t: Type, target: Type | None) -> tuple[ClassT | DynT, DynT] | None:
    if isinstance(target, DynT) and isinstance(t, ClassT | DynT) and t != target:
        return t, target
    return None


class Dispatch(CheckContext):
    boxes: dict[ast.expr, DynT]
    views: dict[ast.expr, OptT | DynT | UnionT | FnT]
    boxings: set[tuple[str, str]]
    self_type: ClassT | None
    copies: Copies
    upcasts: set[tuple[str, str]]
    virtual: dict[tuple[str, str], ast.expr]
    shown_dyn: dict[tuple[str, str], ast.expr]
    open_names: set[str]
    checked: set[str]
    downcasts: dict[tuple[str, str], ast.expr]
    instance_tests: dict[ast.Call, tuple[Narrowed, Narrowed]]
    class_tests: set[ast.Call]
    known: dict[ast.expr, str]
    calls: dict[ast.Call, CallTarget]

    def start_dispatch(self) -> None:
        self.boxes = {}
        self.views = {}
        self.boxings = set()
        self.upcasts = set()
        self.virtual = {}
        self.shown_dyn = {}
        self.open_names = set()
        self.downcasts = {}
        self.instance_tests = {}
        self.known = {}

    def ancestors(self, name: str) -> list[str]:
        base = self.classes[name].base
        return [] if base is None else [base, *self.ancestors(base)]

    def lineage(self, name: str) -> list[str]:
        return [name, *self.ancestors(name)]

    def one_equality(self, t: Type, node: ast.expr) -> None:
        if not isinstance(t, DynT):
            return
        for name in family(self.classes, t):
            own = self.funcs.get(f"{name}.__eq__")
            if name != t.name and (own is None or own.node not in self.copies):
                raise error_at(
                    node,
                    Code.SUBCLASS_AS_BASE,
                    f"`{name}` compares its objects by another `__eq__` than `{t.name}`, and CPython picks one of "
                    "the two by the classes of both objects",
                    help_only(f"let `{name}` inherit `__eq__`, or compare the fields"),
                )

    def is_type_call(self, e: ast.expr) -> bool:
        if not (isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == "type"):
            return False
        taken = (*self.funcs, *self.classes, *self.enums, *self.record_nodes, *self.current().vars, *self.lifted)
        return "type" not in taken

    def type_name(self, e: ast.Attribute) -> Type:
        call = e.value
        assert isinstance(call, ast.Call)
        if call.keywords or len(call.args) != 1 or isinstance(call.args[0], ast.Starred):
            raise error_at(call, Code.INVALID_CALL, "`type` takes one value, as in `type(x).__name__`")
        value = call.args[0]
        if named(value, (UNFINISHED,)) and self.self_type is not None:
            self.read_as(value, self.self_type)
        elif isinstance(value, ast.Constant) and value.value is None:
            self.read_as(value, NONE)
        elif self.expr(value, None, Mode.READ) == NONE:
            raise error_at(value, Code.INVALID_CALL, "`type` takes a value, and this call returns None")
        return STR

    def read_as(self, value: ast.expr, t: Type) -> Type:
        self.types[value], self.uses[value] = t, Mode.READ
        return t

    def instance_call(self, e: ast.Call) -> Type:
        tested = e.args[1] if len(e.args) == 2 and isinstance(e.args[1], ast.Name) else None
        if tested is not None:
            self.not_type_var(tested)
            if self.exception_test(e, tested):
                return BOOL
        if e.keywords or tested is None or tested.id not in {*self.classes, *self.record_nodes, *BUILTIN_CLASSES}:
            raise error_at(
                e,
                Code.INVALID_CALL,
                "`isinstance` takes an object and one class: a builtin type or a class the program defines",
                help_only("test one class at a time, and join the tests with `or`"),
            )
        value = e.args[0]
        t = self.unnarrowed(value) if self.assigned(value) else self.expr(value, None, Mode.READ)
        cls = self.instance_named(tested.id, t, e) or tested.id
        pattern = e in self.class_tests
        inner = t.inner if pattern and isinstance(t, OptT) else t
        if isinstance(inner, UnionT):
            return self.variant_test(e, inner, t, cls)
        always = pattern and cls in self.lineage_of(inner)
        base = None if always else self.tested_class(value, inner, cls)
        narrowed = inner if always else self.class_type(cls)
        key = self.path_key(value)
        if key is not None and narrowed != t:
            self.instance_tests[e] = ({key: narrowed}, {})
            if isinstance(narrowed, DynT) and base is not None:
                self.downcasts.setdefault((base, cls), e)
        self.calls[e] = InstanceOf(cls, always, inner != t)
        return BOOL

    def names_function(self, value: ast.expr) -> bool:
        if not isinstance(value, ast.Name) or value.id not in self.funcs:
            return False
        return self.bindings.key(value) not in self.current().vars

    def callable_call(self, e: ast.Call) -> Type:
        if len(e.args) != 1 or e.keywords:
            raise error_at(e, Code.INVALID_CALL, "`callable` takes one value")
        value = e.args[0]
        var = self.visible(value) if isinstance(value, ast.Name) else None
        if self.names_function(value) or (var is not None and isinstance(var.type, FnT | BoxFnT)):
            self.calls[e] = InstanceOf("callable", always=True)
            return BOOL
        t = self.expr(value, None, Mode.READ)
        if isinstance(t, OptT):
            raise error_at(
                e,
                Code.INVALID_CALL,
                f"`callable` is decided when compiling, and {show(t)} may or may not hold a function",
                help_only("test `is None` first"),
            )
        held = isinstance(t, FnT | ClosureT | BoxFnT) or self.method_of(t, "__call__") is not None
        self.calls[e] = InstanceOf("callable", always=held, never=not held)
        return BOOL

    def lineage_of(self, t: Type) -> list[str]:
        return self.lineage(t.name) if isinstance(t, ClassT | DynT) else runtime_lineage(t)

    def variant_test(self, e: ast.Call, union: UnionT, t: Type, cls: str) -> Type:
        value = e.args[0]
        i = union_member(union, cls)
        if i is None:
            raise error_at(
                value,
                Code.INVALID_ARGUMENT_TYPE,
                f"this {show(union)} value is never a `{cls}`, so the test is always False",
                help_only(f"test one of {', '.join(f'`{runtime_class(m)}`' for m in union.members)}"),
            )
        key = self.path_key(value)
        if key is not None:
            assert isinstance(t, OptT | UnionT)
            left = [m for m in possible(self.narrowed, key, t) if m != union.members[i]]
            self.instance_tests[e] = ({key: union.members[i]}, narrowed_to(key, left) if left else {})
        self.calls[e] = InstanceOf(cls, optional=union != t, variant=i)
        return BOOL

    def tested_class(self, value: ast.expr, t: Type, cls: str) -> str:
        if isinstance(t, OptT) and isinstance(t.inner, DynT | UnionT):
            raise error_at(
                value,
                Code.OPTIONAL_VALUE,
                f"`isinstance` tests an object, and this {show(t)} may be None",
                help_only(f"test `{source_text(value)} is not None and isinstance(...)`"),
            )
        if not isinstance(t, DynT):
            problem = f"this value is always {show(t)}, so the test has one answer"
            hint = "annotate the value with a union or a class that has subclasses, or remove the test"
        elif cls in self.lineage(t.name):
            problem = f"every `{t.name}` is a `{cls}`, so the test is always True"
            hint = "remove the test"
        elif cls not in self.classes or t.name not in self.ancestors(cls):
            problem = f"a `{t.name}` is never a `{cls}`, so the test is always False"
            hint = f"test a value annotated with a class that `{cls}` inherits from"
            if cls in self.module.markers.mixins:
                problem = f"`{cls}` is a base after the first of a class, and objects stand in only for first bases"
                hint = f"test the first base of the class that extends `{cls}`"
        else:
            return t.name
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, problem, help_only(hint))

    def moved_whole(self, e: ast.Name, t: Type, expected: Type | None) -> Type:
        var = self.variable(e)[1]
        if var is None:
            return t
        pair = recast(t, present(var.type))
        if pair is None:
            return t
        source, declared = pair
        target = present(expected)
        if self.holds(target, source):
            self.known[e] = source.name
            return declared
        raise error_at(
            e,
            Code.MOVE_OUT_OF_BORROW,
            f"`{e.id}` is a `{source.name}` only while the `isinstance` test holds, so it moves only where "
            f"a `{declared.name}` or another class `{source.name}` inherits from is taken",
            help_only(f"copy it with `copy.deepcopy({e.id})`"),
        )

    def member_target(self, t: Type, expected: Type | None) -> Type | None:
        union = present(expected)
        if not isinstance(union, UnionT) or t in union.members or not isinstance(t, ClassT | DynT):
            return expected
        found = [m for m in union.members if self.holds(m, t)]
        return found[0] if found else expected

    def holds(self, base: Type | None, t: ClassT | DynT) -> bool:
        return isinstance(base, DynT) and base.name in self.lineage(t.name)

    def stand_in(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type:
        target = present(expected)
        if isinstance(t, ClassT) and isinstance(target, ClassT) and target.name in self.ancestors(t.name):
            raise error_at(
                e,
                Code.SUBCLASS_AS_BASE,
                f"`{t.name}` inherits from `{target.name}` but does not stand in for it",
                help_only(f"take `{t.name}` here, or build `{target.name}` from the fields it needs"),
            )
        pair = recast(t, target)
        if pair is None:
            return t
        t, target = pair
        known = self.known.get(e)
        lowered = known is not None and target.name in self.lineage(known) and t.name in self.ancestors(target.name)
        if lowered:
            self.downcasts.setdefault((t.name, target.name), e)
        elif target.name not in self.lineage(t.name):
            return t
        elif isinstance(t, DynT):
            self.conform(e, t.name, target.name)
            self.upcasts.add((t.name, target.name))
        else:
            self.conform(e, t.name, target.name)
            self.boxings.add((t.name, target.name))
        if isinstance(expected, OptT) and use is Mode.READ and self.is_variable_place(e):
            self.views[e] = expected
        elif use is not Mode.OWN and not isinstance(expected, OptT):
            self.views[e] = target
        else:
            self.boxes[e] = target
        return target

    def conform(self, e: ast.expr, name: str, base: str) -> None:
        fields = self.classes[name].fields
        for field, t in self.classes[base].fields.items():
            if field not in fields:
                problem = f"it has no field `{field}`"
            elif fields[field] != t:
                problem = f"its field `{field}` is {show(fields[field])}, not {show(t)}"
            else:
                continue
            raise error_at(
                e, Code.SUBCLASS_AS_BASE, f"`{name}` cannot stand in for `{base}`: {problem}", help_only(STANDS_IN)
            )

    def holders(self) -> dict[str, set[str]]:
        held: dict[str, set[str]] = {}
        for name, target in self.boxings:
            held.setdefault(target, set()).add(name)
        links = [*self.upcasts, *self.downcasts]
        changed = True
        while changed:
            changed = False
            for source, target in links:
                extra = {y for y in held.get(source, set()) if target in self.lineage(y)} - held.get(target, set())
                if extra:
                    held.setdefault(target, set()).update(extra)
                    changed = True
        return held

    def conforming(self, base: str) -> set[str]:
        return self.holders().get(base, set())

    def virtual_call(self, e: ast.Call, f: ast.Attribute, callee: Func, recv: DynT) -> None:
        if callee.params[0].mode is Mode.OWN:
            raise error_at(
                f,
                Code.INVALID_CALL,
                f"`{f.attr}` takes its object as `own`, which a `{recv.name}` that may hold any subclass cannot give",
                help_only(f"take `self` as read or inout in `{callee.name}`"),
            )
        self.virtual.setdefault((recv.name, f.attr), e)

    def dispatched(self) -> list[Func]:
        names = [f"{x}.{m}" for (base, m) in self.virtual for x in sorted(self.conforming(base) | {base})]
        return [self.funcs[n] for n in dict.fromkeys(names) if n in self.funcs and n not in self.checked]

    def check_dispatch(self) -> None:
        held = self.holders()
        for (base, cls), node in self.downcasts.items():
            for name in sorted(held.get(base, set())):
                if cls in self.lineage(name):
                    self.conform(node, name, cls)
        for (base, m), call in self.virtual.items():
            want = self.funcs[f"{base}.{m}"]
            for name in sorted(self.conforming(base)):
                got = self.funcs.get(f"{name}.{m}")
                if got is not None and got.signature != want.signature:
                    note = Note(span_of(got.node), f"`{name}.{m}` is declared here")
                    message = (
                        f"`{name}.{m}` takes or returns other types than `{base}.{m}`, "
                        f"so a call on `{base}` cannot reach it"
                    )
                    raise error_in(span_of(call), Code.SUBCLASS_AS_BASE, message, (note,))
        for (base, kind), node in self.shown_dyn.items():
            plain = sorted(n for n in self.conforming(base) if not shown_by_class(self.funcs, self.classes, n, kind))
            if plain:
                raise error_at(
                    node,
                    Code.INVALID_ARGUMENT_TYPE,
                    f"`{base}` here may hold a `{plain[0]}`, which has no `@dataclass` of its own, "
                    "so CPython shows and compares only the fields it inherits",
                    help_only(f"add `@dataclass` to `{plain[0]}`"),
                )
