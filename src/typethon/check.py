import ast
from collections.abc import Callable, Generator
from contextlib import contextmanager

from typethon.assignments import Assignments, partial_hint
from typethon.astutil import int_literal, placed, source_text, takes_slice
from typethon.callee import Callee
from typethon.class_attributes import CONSTANT_ASSIGNED
from typethon.class_shape import base_name, is_none
from typethon.codes import Code
from typethon.collect import (
    PINNED,
    RESERVED,
)
from typethon.context import Narrowed
from typethon.dispatch import Dispatch
from typethon.displays import Displays
from typethon.errors import Applicability, CompileError, Diagnostics, Fix, already_named, error_at, help_only, replaced
from typethon.format_spec import FormatField, field
from typethon.function_values import FunctionValues
from typethon.generics import Generics
from typethon.loops import Loops
from typethon.lower import Lowered
from typethon.narrow import Narrowing
from typethon.operators import Operators, require_value
from typethon.patterns import Patterns
from typethon.program import (
    CallTarget,
    Class,
    Destructure,
    Enumeration,
    FnDef,
    ForLoop,
    Fresh,
    Func,
    Gather,
    Program,
    Var,
    field_local,
    public,
)
from typethon.resolve import (
    Resolved,
    defined_before,
    inline_class_body,
    inline_constants,
    inline_defaults,
    resolve_constants,
)
from typethon.statements import Statements
from typethon.syntax import BUILTINS, Module, empty_set, frozen_displays, type_var_bound
from typethon.types import (
    BOOL,
    EXCEPTION,
    FLOAT,
    INT,
    NUMBERS,
    SCALARS,
    STR,
    ClassT,
    ClosureT,
    DictT,
    DynT,
    EnumT,
    FnT,
    FrozenSetT,
    IterT,
    ListT,
    Mode,
    NamedT,
    OptT,
    ParamT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    copied_items,
    is_copy,
    item_type,
    leaves_64_bits,
    member_for,
    member_help,
    printable,
    show,
    sized,
    stored,
    wrapped_by,
)

DISPLAYS: dict[type, str] = {ast.List: "list", ast.Dict: "dict", ast.Set: "set", ast.Tuple: "tuple"}


def displayed(e: ast.expr, expected: Type | None) -> Type | None:
    name = e.func.id if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) else "set"
    return member_for(DISPLAYS.get(type(e), name), expected)


def condition_error(test: ast.expr, t: Type) -> CompileError:
    text = source_text(test)
    operand = text if isinstance(test, ATOMS) else f"({text})"
    message = f"a condition must be bool, got {show(t)}"
    if isinstance(t, OptT):
        tested = f"{operand} is not None"
        fix = Fix(f"test for None: `{tested}`", Applicability.UNSAFE, (replaced(test, tested),))
        return error_at(test, Code.IMPLICIT_TRUTHINESS, message, fix)
    if t in NUMBERS:
        compared = f"{operand} != 0"
        fix = Fix(f"compare it with zero: `{compared}`", Applicability.SAFE, (replaced(test, compared),))
        return error_at(test, Code.IMPLICIT_TRUTHINESS, message, fix)
    return error_at(test, Code.IMPLICIT_TRUTHINESS, message)


ATOMS = ast.Name | ast.Attribute | ast.Call | ast.Subscript | ast.Constant


class Checker(
    Assignments, Narrowing, Loops, Generics, FunctionValues, Callee, Operators, Displays, Patterns, Statements, Dispatch
):
    constant_values: dict[str, ast.expr]
    constant_types: dict[str, Type]
    declared: dict[ast.expr, Type]

    def __init__(self, module: Module, lowered: Lowered, resolved: Resolved, fresh: Fresh, errors: Diagnostics) -> None:
        self.errors = errors
        self.module = module
        self.exceptions = module.bases()
        self.classes: dict[str, Class] = {}
        self.funcs: dict[str, Func] = {}
        self.types: dict[ast.expr, Type] = {}
        self.uses: dict[ast.expr, Mode] = {}
        self.calls: dict[ast.Call, CallTarget] = {}
        self.arguments: dict[ast.Call, list[ast.expr]] = {}
        self.tuple_indexes, self.tuple_slices = {}, {}
        self.destructures: dict[ast.Assign, Destructure] = {}
        self.fresh_subscripts: set[ast.Subscript] = set()
        self.wraps: dict[ast.expr, OptT | UnionT] = {}
        self.start_dispatch()
        self.for_loops: dict[ast.For, ForLoop] = {}
        self.truthy: set[ast.expr] = set()
        self.tests: set[ast.BoolOp] = set()
        self.comprehensions: dict[ast.expr, tuple[str, ast.stmt, Gather]] = {}
        self.collected: dict[str, Type | None] = {}
        self.generators, self.pinned = {}, set()
        self.fresh = fresh
        self.bindings = resolved.bindings
        self.free = resolved.free
        self.keyed, self.entered, self.getters = lowered.keyed, lowered.entered, {}
        self.taken, self.lifted = lowered.taken, lowered.lifted
        self.chained, self.matches, self.class_tests = lowered.chained, lowered.matches, lowered.class_tests
        self.otherwise, self.unwrapped, self.lookups, self.prechecked = {}, {}, set(), set()
        self.constructed = lowered.fields
        self.assembled, self.unpacked = lowered.assembled, lowered.unpacked
        self.copies, self.lone = lowered.copies, lowered.lone
        self.lowered, self.type_vars, self.type_args, self.given = lowered, module.type_vars, {}, {}
        self.start_generics(module)
        self.checked: set[str] = set()
        self.formats: dict[ast.FormattedValue, FormatField] = {}
        self.receivers: set[ast.Call] = set()
        self.frozen: set[ast.Set] = set()
        self.constant_values, self.constant_types, self.declared = {}, {}, {}
        self.record_nodes, self.records, self.record_defaults, self.resolving = module.records, {}, {}, set()
        self.partial: dict[str, tuple[ast.Name, ast.expr]] = {}
        self.aliases: list[tuple[str, str]] = []
        self.narrowed: dict[str, Type] = {}
        self.killed: list[set[str]] = []
        self.math, self.enums, self.members = module.math, module.enums, {}
        self.copy_module, self.import_line = module.copy, module.import_line
        self.func: Func | None = None
        self.self_type: ClassT | None = None
        self.loops, self.handling = 0, 0
        self.exception_reads: set[ast.Name] = set()
        self.raises: dict[ast.Raise, tuple[str, ast.expr | None]] = {}
        self.catches: dict[ast.ExceptHandler, tuple[str, ...]] = {}

    def run(self) -> Program:
        self.collect_items()
        self.check_all([f for f in self.funcs.values() if f.node not in self.copies])
        if not self.module.executable:
            for func in [f for f in self.funcs.values() if f.node in self.copies and public(f.name)]:
                self.trial(func)
        with self.errors.within():
            self.check_dispatch()
        self.check_generator_cycles()
        self.check_exports()
        self.funcs = {name: f for name, f in self.funcs.items() if name in self.checked and self.emitted(f)}
        generic = {name for name, c in self.instances.items() if any(map(self.generic_in, c.args))}
        self.classes = {
            name: c for name, c in self.classes.items() if name not in self.type_vars and name not in generic
        }
        order = [name for name in self.class_order() if name in self.classes]
        return Program(
            classes=self.classes,
            class_order=order,
            enums=self.enums,
            members=self.members,
            funcs=self.funcs,
            types=self.types,
            uses=self.uses,
            calls=self.calls,
            arguments=self.arguments,
            tuple_indexes=self.tuple_indexes,
            tuple_slices=self.tuple_slices,
            destructures=self.destructures,
            fresh_subscripts=self.fresh_subscripts,
            wraps=self.wraps,
            unwrapped=self.unwrapped,
            for_loops=self.for_loops,
            truthy=self.truthy,
            comprehensions=self.comprehensions,
            formats=self.formats,
            receivers=self.receivers,
            frozen=self.frozen,
            bindings=self.bindings,
            keyed=self.keyed,
            entered=self.entered,
            getters=self.getters,
            raises=self.raises,
            catches=self.catches,
            exports=self.module.exports,
            exceptions=self.exceptions,
            postponed=self.module.postponed,
            boxes=self.boxes,
            views=self.views,
            lookups=self.lookups,
            boxings={(c, t) for c, t in self.boxings if c in self.classes and t in self.classes},
            records={name: (t, self.record_defaults[name]) for name, t in self.records.items()},
            copies=self.copies,
        )

    def calls_in(self, func: Func) -> list[ast.Call]:
        nodes = [self.getters.get(n, n) if isinstance(n, ast.Attribute) else n for n in ast.walk(func.node)]
        return [n for n in nodes if isinstance(n, ast.Call)]

    def made_iterators(self, func: Func) -> list[tuple[ast.Call, str]]:
        targets = [(n, self.calls.get(n)) for n in self.calls_in(func)]
        return [(n, t.name) for n, t in targets if isinstance(t, FnDef) and self.funcs[t.name].generator]

    def check_generator_cycles(self) -> None:
        made = {name: self.made_iterators(f) for name, f in self.funcs.items() if f.generator and name in self.checked}
        for name, calls in made.items():
            for call, target in calls:
                reached, stack = set(), [target]
                while stack:
                    current = stack.pop()
                    if current not in reached:
                        reached.add(current)
                        stack += [t for _, t in made.get(current, [])]
                if name in reached:
                    with self.errors.within(self.funcs[name].node):
                        raise error_at(
                            call,
                            Code.INVALID_GENERATOR,
                            f"generator `{name}` makes a `{target}` iterator, which makes a `{name}` iterator again, "
                            "so its state would hold itself",
                            help_only("build the items in a function that returns a list, and loop over that list"),
                        )
                    break

    def check_once(self, func: Func) -> None:
        if func.node in self.errors.broken or func.name in self.checked:
            return
        self.checked.add(func.name)
        with self.errors.within(func.node, self.copies.get(func.node)):
            self.check_body(func)

    @contextmanager
    def aside(self) -> Generator[None]:
        names = ("func", "self_type", "loops", "handling", "partial", "aliases", "narrowed", "killed", "declared")
        saved = {name: getattr(self, name) for name in (*names, "type_args")}
        try:
            yield
        finally:
            for name, value in saved.items():
                setattr(self, name, value)

    def check_aside(self, func: Func) -> None:
        with self.aside():
            self.check_once(func)

    def check_all(self, pending: list[Func]) -> None:
        while pending:
            for func in pending:
                self.check_once(func)
            lifted = [f for name, f in self.funcs.items() if name in self.lifted and name not in self.checked]
            found = {f.name: f for f in [*self.called_copies(pending), *self.dispatched(), *lifted]}
            pending = list(found.values())

    def called_copies(self, funcs: list[Func]) -> list[Func]:
        targets = [self.calls.get(n) for f in funcs for n in self.calls_in(f)]
        called = dict.fromkeys(t.name for t in targets if isinstance(t, FnDef))
        return [self.funcs[name] for name in called if name in self.funcs and name not in self.checked]

    def trial(self, func: Func) -> None:
        errors, before, funcs = self.errors, set(self.checked), dict(self.funcs)
        self.errors = Diagnostics()
        self.check_all([func])
        if self.errors.found:
            self.checked, self.funcs = before, funcs
        self.errors = errors

    def stand_in_class(self, name: str, node: ast.Assign) -> None:
        stand_in = placed(ast.ClassDef(name, [], [], [ast.Pass()], []), node)
        self.classes[name] = Class(name, {}, stand_in)
        bound = type_var_bound(node)
        if bound is None:
            return
        if bound not in self.classes or bound in self.type_vars:
            assert isinstance(node.value, ast.Call)
            raise error_at(
                node.value.keywords[0].value,
                Code.INVALID_GENERIC,
                f"`{bound}` is not a class of this module, so it cannot bound `{name}`",
            )
        self.bounds[name] = bound

    def each_class(self, phase: Callable[[ast.ClassDef], None]) -> None:
        done: set[str] = set()
        i = 0
        while i < len(self.class_nodes):
            self.base_first(phase, self.class_nodes[i], done)
            i += 1
        self.phases.append(phase)

    def base_first(self, phase: Callable[[ast.ClassDef], None], node: ast.ClassDef, done: set[str]) -> None:
        if node.name in done:
            return
        done.add(node.name)
        base = self.classes[node.name].base
        if base is not None:
            self.base_first(phase, self.classes[base].node, done)
        self.class_phase(phase, node)

    def constructed_fields(self, node: ast.ClassDef) -> None:
        if node.name in self.constructed:
            self.constructor_fields(node)

    def collect_items(self) -> list[str]:
        class_nodes, func_nodes = self.module.classes, self.module.funcs
        for node in class_nodes:
            with self.errors.within():
                self.declare_class(node)
        self.open_names = {c.base for c in self.classes.values() if c.base is not None}
        for name, node in self.type_vars.items():
            with self.errors.within():
                self.stand_in_class(name, node)
        with self.errors.within():
            self.constants(func_nodes, class_nodes)
        self.errors.abort_if_errors()
        for node in list(class_nodes):
            with self.errors.within():
                self.link_base(node)
        for name in list(self.instances):
            with self.errors.within(None, self.instances[name].note):
                self.subclass_copies(name, self.classes[name].node)
        self.errors.abort_if_errors()
        self.each_class(self.class_fields)
        self.errors.abort_if_errors()
        for node in func_nodes:
            with self.errors.within():
                self.signature(node)
        self.each_class(self.method_signatures)
        if self.module.guard:
            with self.errors.within():
                self.check_main()
        self.errors.abort_if_errors()
        self.each_class(self.constructed_fields)
        self.errors.abort_if_errors()
        for name, bound in self.bounds.items():
            self.classes[name].fields = self.classes[bound].fields
        return self.class_order()

    def plain_class(self, t: Type, node: ast.expr) -> str | None:
        work, seen = [t], set()
        while work:
            t = work.pop()
            work += components(t)
            if isinstance(t, DynT):
                self.shown_dyn.setdefault(t.name, node)
            if isinstance(t, ClassT | DynT) and t.name not in seen:
                seen.add(t.name)
                if not self.classes[t.name].dataclass:
                    return t.name
                work += self.classes[t.name].fields.values()
        return None

    def require_shown(self, t: Type, node: ast.expr, code: Code) -> None:
        name = self.plain_class(t, node)
        if name is not None:
            raise error_at(
                node,
                code,
                f"cannot show `{name}`: CPython prints its address",
                help_only("add `@dataclass` for a repr"),
            )

    def constructor_fields(self, node: ast.ClassDef) -> None:
        func = self.funcs[f"{node.name}.__init__"]
        with self.errors.within(func.node):
            self.check_body(func)
            self.checked.add(func.name)
            spelled = {var.name: var.type for var in func.vars.values()}
            fields = {name: spelled[field_local(name)] for name in self.constructed[node.name]}
            self.classes[node.name].fields = fields
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name in fields:
                    raise self.field_conflict(item, node.name)

    def declare_class(self, node: ast.ClassDef) -> None:
        if node.name in RESERVED or node.name in self.classes:
            raise already_named(node, node.name, "class")
        base = base_name(node) if node.bases and isinstance(node.bases[0], ast.Name) else None
        self.classes[node.name] = Class(node.name, {}, node, dataclass=bool(node.decorator_list), base=base)

    def check_exports(self) -> None:
        for name in self.module.exports or []:
            if name in self.generic_classes:
                with self.errors.within():
                    raise error_at(
                        self.classes[name].node,
                        Code.INVALID_EXPORT,
                        f"`{name}` is generic, so typethon compiles a copy only for the types the module uses",
                        help_only("export a class or function that holds the types Python passes"),
                    )
            func = self.funcs.get(name)
            if func is not None and func.patterns:
                with self.errors.within():
                    raise error_at(
                        func.node,
                        Code.INVALID_EXPORT,
                        f"`{name}` is generic, so typethon compiles a copy only for the types the module calls it with",
                        help_only("export a function that calls it with the types Python passes"),
                    )

    def check_body(self, func: Func) -> None:
        self.func = func
        self.type_args = func.type_args
        if func.patterns and func.template is None:
            self.iterable_uses(func)
        self.self_type = ClassT(func.owner) if func.owner else None
        self.loops = 0
        self.handling = 0
        self.partial = {}
        self.aliases = []
        self.narrowed = {}
        self.killed = []
        inlined = inline_constants(func.node, self.free[func.node], self.constant_values)
        self.declared = {e: self.constant_types[name] for e, name in inlined.items() if name in self.constant_types}
        self.frozen |= frozen_displays(func.node)
        self.block(func.node.body)
        self.unfilled()
        self.share_mutability(func)

    def constants(self, func_nodes: list[ast.FunctionDef], class_nodes: list[ast.ClassDef]) -> None:
        declared = self.module.constants
        for node in [*func_nodes, *class_nodes]:
            self.frozen |= frozen_displays(node)
        values = resolve_constants({name: c.value for name, c in declared.items()})
        for name, value in values.items():
            if name in RESERVED or name in self.classes or name in [f.name for f in func_nodes]:
                raise already_named(declared[name].value, name, "constant")
            annotation = declared[name].annotation
            expected = None if annotation is None else self.resolve(annotation)
            values[name] = self.constant_value(value, expected, name)
            if isinstance(expected, VarTupleT | FrozenSetT):
                self.constant_types[name] = expected
        for cls in class_nodes:
            inline_class_body(cls, defined_before(values, declared, cls))
        for func in func_nodes:
            inline_defaults(func, defined_before(values, declared, func))
        for record in self.record_nodes.values():
            self.defaults_of(record, defined_before(values, declared, record))
        self.constant_values = values

    def is_variable_place(self, e: ast.expr) -> bool:
        return isinstance(e, ast.Name) or (
            isinstance(e, ast.Attribute | ast.Subscript) and self.place_base(e) is not None
        )

    def place_base(self, e: ast.Attribute | ast.Subscript) -> Type | None:
        if self.enum_named(e) is not None:
            return None
        base = self.variable_place(e.value)
        if base is None or isinstance(base, EnumT) or self.getter(e, base) is not None:
            return None
        if isinstance(e, ast.Subscript) and (base == STR or isinstance(e.slice, ast.Slice)):
            return None
        return base

    def variable_place(self, e: ast.expr) -> Type | None:
        if isinstance(e, ast.Name):
            return self.place_type(e)
        if not isinstance(e, ast.Attribute | ast.Subscript) or (base := self.place_base(e)) is None:
            return None
        self.types[e] = self.member_type(e, base)
        return self.types[e]

    def check_name(self, name: str, node: ast.AST) -> None:
        if (
            name in RESERVED
            or name in self.classes
            or name in self.enums
            or name in self.record_nodes
            or (name in self.funcs and self.func is not None)
        ):
            raise already_named(node, name, "variable")

    def current(self) -> Func:
        assert self.func is not None
        return self.func

    def loop(self, body: list[ast.stmt], names: Narrowed | None = None) -> None:
        self.kill_assigned(body, lent=True)
        self.loops += 1
        self.narrowed_block(body, names or {})
        self.loops -= 1

    def condition(self, test: ast.expr) -> None:
        if isinstance(test, ast.BoolOp):
            self.tests.add(test)
        t = self.expr(test, BOOL, Mode.READ)
        if sized(t):
            self.truthy.add(test)
        elif t != BOOL:
            raise condition_error(test, t)

    def variable(self, target: ast.Name) -> tuple[Func, Var | None]:
        func = self.current()
        return func, func.vars.get(self.bindings.key(target))

    def place_type(self, e: ast.expr) -> Type:
        if isinstance(e, ast.Name):
            t = self.name_type(e)
        elif isinstance(e, ast.Attribute | ast.Subscript) and (base := self.variable_place(e.value)) is not None:
            t = self.member_type(e, base)
        else:
            raise error_at(e, Code.INVALID_ASSIGNMENT, "can only assign to a variable, a field or a list element")
        self.types[e] = t
        return t

    def name_type(self, e: ast.Name) -> Type:
        name = self.bindings.key(e)
        if name in self.partial:
            raise error_at(
                e,
                Code.MISSING_ANNOTATION,
                f"`{e.id}` is used before its item type is known; {partial_hint(*self.partial[name], True)}",
            )
        var = self.current().vars.get(name)
        if var is not None:
            return self.narrowed_type(e, var.type)
        self.not_type_var(e)
        if e.id in self.funcs or e.id in self.classes:
            raise error_at(e, Code.INVALID_CALL, f"`{e.id}` must be called")
        if e.id in BUILTINS:
            raise error_at(
                e,
                Code.LENT_FUNCTION,
                f"the builtin `{e.id}` is not a function value",
                help_only(f"pass a lambda that calls it, like `lambda x: {e.id}(x)`"),
            )
        raise error_at(e, Code.UNRESOLVED_REFERENCE, f"`{e.id}` is not defined")

    def field_type(self, e: ast.Attribute, base: Type) -> Type:
        if isinstance(base, NamedT):
            return self.record_field(e, base)
        if isinstance(base, EnumT):
            raise error_at(e, Code.INVALID_ASSIGNMENT, f"the `{e.attr}` of an enum member cannot be changed")
        if not isinstance(base, ClassT | DynT):
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"{show(base)} has no fields")
        fields = self.classes[base.name].fields
        if self.getter(e, base) is not None:
            constant = e.attr in self.module.attributes
            message = CONSTANT_ASSIGNED.format(name=e.attr) if constant else f"property `{e.attr}` has no setter"
            raise error_at(e, Code.INVALID_ASSIGNMENT, message)
        if e.attr not in fields:
            first = isinstance(e.ctx, ast.Store) and base.name in self.constructed
            limit = self.bounds.get(base.name)
            raise error_at(
                e,
                Code.UNRESOLVED_ATTRIBUTE,
                f"`{base.name}` has no field `{e.attr}`",
                help_only(f"assign `self.{e.attr}` in `__init__` first")
                if first
                else help_only(
                    f"`{base.name}` stands for `{limit}` or any subclass, so it has only the fields of `{limit}`"
                )
                if limit
                else None,
            )
        return fields[e.attr]

    def record_field(self, e: ast.Attribute, base: NamedT) -> Type:
        if e.attr not in base.names:
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"`{base.name}` has no field `{e.attr}`")
        if not isinstance(e.ctx, ast.Load):
            raise error_at(
                e,
                Code.INVALID_ASSIGNMENT,
                f"the fields of NamedTuple `{base.name}` cannot be changed, as in CPython",
                help_only(f"build a new `{base.name}`, or make it a `@dataclass` class"),
            )
        self.tuple_indexes[e] = base.names.index(e.attr)
        return base.elems[self.tuple_indexes[e]]

    def member_type(self, e: ast.Attribute | ast.Subscript, base: Type) -> Type:
        require_value(base, e)
        entered = isinstance(e, ast.Subscript) and e in self.entered
        return self.entry_type(e, base) if entered else self.stored_type(e, base)

    def stored_type(self, e: ast.Attribute | ast.Subscript, base: Type) -> Type:
        if isinstance(e, ast.Attribute) and isinstance(e.ctx, ast.Load):
            return self.narrowed_type(e, self.field_type(e, base))
        if isinstance(e, ast.Attribute):
            return self.field_type(e, base)
        if base == STR:
            raise error_at(
                e, Code.INVALID_ASSIGNMENT, "a string cannot be changed in place", help_only("build a new string")
            )
        if isinstance(base, TupleT):
            return base.elems[self.tuple_index(e, base)]
        keyed = e.slice if isinstance(e.slice, ast.Call) and e.slice in self.keyed else None
        item = item_type(base)
        if isinstance(base, SetT | DictT) and keyed is not None and item is not None:
            return self.list_item(ListT(item), keyed)
        if isinstance(base, DictT):
            self.key_of(base, e.slice)
            return base.value
        if not isinstance(base, ListT):
            if keyed is not None:
                raise error_at(
                    keyed,
                    Code.INVALID_ARGUMENT_TYPE,
                    f"`{source_text(keyed.func)}` with a key takes a list, got {show(base)}",
                )
            raise error_at(e, Code.INVALID_INDEX, f"only lists can be indexed, got {show(base)}")
        if isinstance(e.slice, ast.Slice):
            raise error_at(
                e,
                Code.UNSUPPORTED_SYNTAX,
                "a slice can be assigned or deleted, and not changed with an operator",
                help_only("write `xs[a:b] = xs[a:b] + ys`"),
            )
        return self.list_item(base, e.slice)

    def list_item(self, t: ListT, index: ast.expr) -> Type:
        if self.expr(index, INT, Mode.READ) != INT:
            raise error_at(index, Code.INVALID_INDEX, "a list index must be int")
        return t.elem

    def tuple_slice(self, e: ast.Subscript, base: TupleT) -> Type:
        assert isinstance(e.slice, ast.Slice)
        values = [self.literal_bound(b) for b in (e.slice.lower, e.slice.upper, e.slice.step)]
        if values[2] == 0:
            raise error_at(e, Code.INVALID_INDEX, "slice step cannot be zero")
        kept = tuple(range(len(base.elems))[slice(*values)])
        if not kept:
            raise error_at(
                e,
                Code.INVALID_INDEX,
                f"this slice of {show(base)} has no items, and a tuple of fixed length is never empty",
                help_only("use a `tuple[T, ...]`, which can be empty"),
            )
        picked = TupleT(tuple(base.elems[i] for i in kept))
        self.tuple_slices[e] = kept
        self.fresh_subscripts.add(e)
        return copied_items(picked, e, "`t[a:b]`")

    def literal_bound(self, b: ast.expr | None) -> int | None:
        if b is None:
            return None
        value = int_literal(b)
        if value is None:
            raise error_at(
                b,
                Code.INVALID_INDEX,
                "a slice of a tuple needs int literals, as its length is its type",
                help_only("annotate it `tuple[T, ...]` to slice with any int"),
            )
        return value

    def tuple_index(self, e: ast.Subscript, base: TupleT) -> int:
        i = int_literal(e.slice)
        if i is None:
            raise error_at(e, Code.INVALID_INDEX, "a tuple index must be an int literal")
        if not -len(base.elems) <= i < len(base.elems):
            raise error_at(e, Code.INVALID_INDEX, f"tuple index {i} is out of range for {show(base)}")
        self.tuple_indexes[e] = i % len(base.elems)
        return self.tuple_indexes[e]

    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        if use is Mode.INOUT and isinstance(expected, OptT):
            self.kill_paths({self.path_key(e)}, set())
        t = self.infer(e, self.declared.get(e) if expected is None else expected, use)
        if isinstance(t, IterT) and e not in self.pinned:
            raise error_at(
                e,
                Code.PINNED_ITERATOR,
                "an iterator can only be stored in a variable, looped over with `for` or passed to `next`",
                help_only(PINNED),
            )
        self.types[e] = t
        self.uses[e] = use
        t = self.stand_in(e, t, self.member_target(t, expected), use)
        return self.coerce(e, t, expected, use)

    def coerce(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type:
        if isinstance(t, ParamT) and isinstance(expected, ClassT | DynT) and self.bounds.get(t.name) == expected.name:
            return expected
        if isinstance(t, ClosureT) and isinstance(expected, FnT):
            return self.lent_function(e, t, expected)
        if wrapped_by(t, expected) and use is not Mode.INOUT:
            assert isinstance(expected, OptT | UnionT)
            if (use is Mode.READ and not is_copy(t) and self.is_variable_place(e)) or e in self.views:
                self.views[e] = expected
            else:
                self.wraps[e] = expected
            return expected
        if use is Mode.INOUT and not self.is_variable_place(e):
            raise error_at(e, Code.INVALID_INOUT, "an inout argument must be a variable, a field or a list element")
        if use is Mode.INOUT:
            self.note_change(e)
        return t

    def infer(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        handler = getattr(self, f"infer_{type(e).__name__}", None)
        if handler is None:
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"unsupported expression `{source_text(e)}`")
        if isinstance(e, ast.List | ast.Dict | ast.Set | ast.Tuple) or empty_set(e):
            expected = displayed(e, expected)
        return handler(e, expected, use)

    def infer_Constant(self, e: ast.Constant, expected: Type | None, use: Mode) -> Type:
        if e.value is None and isinstance(expected, OptT):
            return expected
        return self.constant(e)

    def infer_Name(self, e: ast.Name, expected: Type | None, use: Mode) -> Type:
        t = self.name_type(e)
        self.unlent(e, t, expected)
        if t == EXCEPTION and e not in self.exception_reads:
            raise error_at(
                e,
                Code.INVALID_EXCEPT,
                f"the caught exception `{e.id}` can only be printed, passed to `str()`, put in an f-string or raised",
            )
        return self.moved_whole(e, t, expected) if use is Mode.OWN else t

    def infer_NamedExpr(self, e: ast.NamedExpr, expected: Type | None, use: Mode) -> Type:
        self.assign(e.target, e.value, None)
        self.uses[e.target] = use
        return self.infer_Name(e.target, expected, use)

    def infer_Attribute(self, e: ast.Attribute | ast.Subscript, expected: Type | None, use: Mode) -> Type:
        named = self.named_attribute(e)
        if named is not None:
            return named
        base = self.base_type(e.value)
        made = self.made_attribute(e, base)
        if made is not None:
            return made
        if isinstance(e, ast.Subscript) and base == STR and e not in self.entered:
            self.index_bounds(e, "string")
            return STR
        if takes_slice(e) and isinstance(base, ListT):
            self.index_bounds(e, "list")
            return copied_items(base, e, "`xs[a:b]`")
        if takes_slice(e) and isinstance(base, TupleT):
            return self.tuple_slice(e, base)
        return self.member_type(e, base)

    infer_Subscript = infer_Attribute

    def enum_named(self, e: ast.Attribute | ast.Subscript) -> Enumeration | None:
        return self.enums.get(e.value.id) if isinstance(e.value, ast.Name) else None

    def named_attribute(self, e: ast.expr) -> Type | None:
        if not isinstance(e, ast.Attribute):
            return None
        if e.attr == "__name__" and self.is_type_call(e.value):
            return self.type_name(e)
        enum = self.enum_named(e)
        return None if enum is None else self.enum_member(e, enum)

    def made_attribute(self, e: ast.expr, base: Type) -> Type | None:
        getter = self.getter(e, base)
        if not isinstance(e, ast.Attribute):
            return None
        if getter is not None:
            return self.property_read(e, getter, base)
        return self.enum_attribute(e, base) if isinstance(base, EnumT) else None

    def enum_member(self, e: ast.Attribute, enum: Enumeration) -> Type:
        if e.attr not in enum.members:
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"`{enum.name}` has no member `{e.attr}`")
        if not isinstance(e.ctx, ast.Load):
            raise error_at(e, Code.INVALID_ASSIGNMENT, f"`{enum.name}.{e.attr}` is a member and cannot be changed")
        self.members[e] = enum.members.index(e.attr)
        return EnumT(enum.name)

    def enum_attribute(self, e: ast.Attribute, base: EnumT) -> Type:
        if e.attr not in ("name", "value"):
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"an enum member has `name` and `value`, not `{e.attr}`")
        self.expr(e.value, None, Mode.READ)
        return STR if e.attr == "name" else self.enums[base.name].value_type()

    def index_bounds(self, e: ast.Subscript, kind: str) -> None:
        self.slice_bounds(e.slice, kind)
        self.fresh_subscripts.add(e)

    def slice_bounds(self, part: ast.expr, kind: str) -> None:
        bounds = [part]
        if isinstance(part, ast.Slice):
            bounds = [b for b in (part.lower, part.upper, part.step) if b is not None]
        for b in bounds:
            if self.expr(b, INT, Mode.READ) != INT:
                raise error_at(b, Code.INVALID_INDEX, f"a {kind} index must be int")

    def infer_BoolOp(self, e: ast.BoolOp, expected: Type | None, use: Mode) -> Type:
        saved = dict(self.narrowed)
        for v in e.values:
            self.bool_operand(e, v)
            when_true, when_false = self.narrowing(v)
            self.narrow(when_true if isinstance(e.op, ast.And) else when_false)
        self.narrowed = saved
        return BOOL

    def bool_operand(self, e: ast.BoolOp, v: ast.expr) -> None:
        if e in self.tests:
            self.condition(v)
            return
        if self.expr(v, BOOL, Mode.READ) == BOOL:
            return
        first = source_text(e.values[0])
        if isinstance(e.op, ast.Or):
            raise error_at(
                v,
                Code.IMPLICIT_TRUTHINESS,
                "`or` gives back one of its operands in CPython",
                help_only(f"write `{first} if {first} else ...`"),
            )
        raise error_at(
            v,
            Code.IMPLICIT_TRUTHINESS,
            "`and` gives back one of its operands in CPython",
            help_only(f"write `... if {first} else {first}`"),
        )

    def infer_JoinedStr(self, e: ast.JoinedStr, expected: Type | None, use: Mode) -> Type:
        for v in e.values:
            if isinstance(v, ast.FormattedValue):
                self.formatted(v)
        return STR

    def formatted(self, v: ast.FormattedValue) -> None:
        if v.conversion not in (-1, ord("s")):
            raise error_at(v, Code.INVALID_FORMAT, "an f-string field takes only the `!s` and `!r` conversions")
        self.reads_exception(v.value)
        t = self.expr(v.value, None, Mode.READ)
        if v.value in self.lone and isinstance(t, TupleT):
            raise error_at(
                v.value,
                Code.INVALID_FORMAT,
                "`%` formats the items of a tuple, not the tuple",
                help_only(
                    f"pass one value per field, as `% (a, b)`, or `% ({source_text(v.value)},)` to show the tuple"
                ),
            )
        spec = v.format_spec
        if t == EXCEPTION and spec is not None:
            raise error_at(
                spec, Code.INVALID_FORMAT, "a caught exception takes no format spec, as CPython's exceptions do not"
            )
        compound = t not in (*SCALARS, EXCEPTION)
        if compound and not printable(t):
            raise error_at(v.value, Code.INVALID_FORMAT, f"an f-string field cannot show {show(t)}")
        self.require_shown(t, v.value, Code.INVALID_FORMAT)
        if compound and spec is not None and v.conversion != ord("s") and not isinstance(t, EnumT):
            raise error_at(
                spec,
                Code.INVALID_FORMAT,
                f"{show(t)} takes no format spec here, as each of its types reads a spec its own way"
                if isinstance(t, UnionT)
                else f"{show(t)} takes no format spec, as in CPython",
                member_help(t) or help_only("write `!s` to format its text"),
            )
        assert spec is None or isinstance(spec, ast.JoinedStr)
        if spec is not None and not all(isinstance(p, ast.Constant) for p in spec.values):
            raise error_at(spec, Code.INVALID_FORMAT, "a format spec cannot contain `{...}`")
        text = "".join(str(p.value) for p in spec.values if isinstance(p, ast.Constant)) if spec else ""
        try:
            self.formats[v] = field(t, compound or v.conversion == ord("s"), text)
        except ValueError as err:
            raise error_at(v, Code.INVALID_FORMAT, str(err)) from None

    def infer_IfExp(self, e: ast.IfExp, expected: Type | None, use: Mode) -> Type:
        self.condition(e.test)
        narrowed = self.narrowing(e.test)
        optional = None if expected is not None else self.optional_branches(e, use, narrowed)
        if optional is not None:
            return optional
        body = self.branch(e.body, expected, use, narrowed[0])
        orelse = self.branch(e.orelse, expected or body, use, narrowed[1])
        if body != orelse:
            raise error_at(
                e, Code.MISMATCHED_TYPES, f"both branches must have one type, got {show(body)} and {show(orelse)}"
            )
        return body

    def optional_branches(self, e: ast.IfExp, use: Mode, narrowed: tuple[Narrowed, Narrowed]) -> Type | None:
        nones = [b for b in (e.body, e.orelse) if is_none(b)]
        if len(nones) != 1:
            return None
        other = e.orelse if nones[0] is e.body else e.body
        t = stored(self.branch(other, None, use, narrowed[0] if other is e.body else narrowed[1]), other)
        optional = t if isinstance(t, OptT) else OptT(t)
        self.coerce(other, t, optional, use)
        self.branch(nones[0], optional, use, narrowed[0] if nones[0] is e.body else narrowed[1])
        return optional

    def branch(self, e: ast.expr, expected: Type | None, use: Mode, names: Narrowed) -> Type:
        saved = dict(self.narrowed)
        self.narrow(names)
        t = self.expr(e, expected, use)
        self.narrowed = saved
        return t

    def infer_Call(self, e: ast.Call, expected: Type | None, use: Mode) -> Type:
        if empty_set(e):
            assert isinstance(e.func, ast.Name)
            if not isinstance(expected, SetT):
                raise error_at(
                    e,
                    Code.MISSING_ANNOTATION,
                    f"cannot infer the type of `{e.func.id}()`",
                    help_only(f"annotate it like `s: {e.func.id}[int] = {e.func.id}()`"),
                )
            t = (FrozenSetT if e.func.id == "frozenset" else SetT)(expected.elem)
            self.calls[e] = t
            return t
        template = self.generic_called(e)
        t = self.call(e) if template is None else self.construct_generic(e, template, expected)
        if e in self.lookups and use is Mode.OWN:
            raise error_at(
                e,
                Code.MOVE_OUT_OF_BORROW,
                "`get` lends the value the dict stores, as CPython returns the stored object, so it cannot be moved",
                help_only("bind it to a new name without an annotation, or copy it with `copy.deepcopy(...)`"),
            )
        return t

    def infer_Yield(self, e: ast.Yield, expected: Type | None, use: Mode) -> Type:
        raise error_at(
            e,
            Code.INVALID_GENERATOR,
            "`yield` is a statement of its own; a generator takes no value sent in",
        )

    def infer_Lambda(self, e: ast.Lambda, expected: Type | None, use: Mode) -> Type:
        raise error_at(
            e, Code.UNSUPPORTED_SYNTAX, "a lambda is supported only as the `key` of sorted, list.sort, min and max"
        )

    def constant(self, e: ast.Constant) -> Type:
        v = e.value
        if isinstance(v, bool):
            return BOOL
        if isinstance(v, int):
            if leaves_64_bits(v):
                raise error_at(e, Code.INTEGER_OVERFLOW, "integer literal does not fit in 64 bits")
            return INT
        if isinstance(v, float):
            return FLOAT
        if isinstance(v, str):
            return STR
        if v is None:
            raise error_at(e, Code.OPTIONAL_VALUE, "`None` needs a `T | None` type here")
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"unsupported literal `{source_text(e)}`")


def check_types(module: Module, lowered: Lowered, resolved: Resolved, fresh: Fresh, errors: Diagnostics) -> Program:
    return Checker(module, lowered, resolved, fresh, errors).run()
