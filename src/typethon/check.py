import ast
from collections.abc import Callable, Generator
from contextlib import contextmanager

from typethon.assignments import VIEWED, Assignments, needs_optional
from typethon.astutil import called_name, empty_set, is_none, placed, source_text
from typethon.awaits import Awaits
from typethon.callee import Callee
from typethon.class_shape import base_name
from typethon.codes import Code
from typethon.collect import (
    PINNED,
    RESERVED,
    SHADOWED,
    shadowable,
)
from typethon.context import LoopExits, Narrowed
from typethon.dataclass_calls import DataclassCalls
from typethon.dataclass_shape import class_options
from typethon.dispatch import Dispatch
from typethon.displays import Displays
from typethon.enum_calls import EnumCalls
from typethon.errors import Applicability, CompileError, Diagnostics, Fix, already_named, error_at, help_only, replaced
from typethon.files import FILE_ONLY
from typethon.format_spec import FormatField, field
from typethon.fs_calls import FsCalls
from typethon.generics import Generics
from typethon.library_objects import LibraryObjects, delegates
from typethon.loops import Loops
from typethon.lower import Lowered
from typethon.method_values import MethodValues
from typethon.narrow import Narrowing
from typethon.native_calls import NativeCalls
from typethon.operators import Operators
from typethon.patterns import Patterns
from typethon.places import Places
from typethon.program import (
    INIT,
    CallTarget,
    Class,
    Destructure,
    FnDef,
    ForLoop,
    Fresh,
    Func,
    Gather,
    Program,
    Rewrite,
    Var,
    defaulted_get,
    field_local,
    public,
    shown_name,
)
from typethon.resolve import (
    Resolved,
    defined_before,
    inline_class_body,
    inline_constants,
    inline_defaults,
    resolve_constants,
)
from typethon.special import SPECIAL, generated_from_fields, shown_by_class
from typethon.sqlite_calls import SqliteCalls
from typethon.statements import Statements
from typethon.syntax import Module, frozen_displays, type_var_bound
from typethon.system_calls import SystemCalls
from typethon.temporals import literal_spec
from typethon.typed_dict_calls import TypedCalls
from typethon.types import (
    BFILE,
    BOOL,
    BYTES,
    EXCEPTION,
    FILE,
    FLOAT,
    INT,
    JSONV,
    LIBRARY,
    NONE,
    SCALARS,
    STR,
    ZERO_IS_FALSE,
    AsyncIterT,
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    DynT,
    EnumT,
    FnT,
    FrozenSetT,
    IterT,
    Kind,
    Mode,
    OptT,
    ParamT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    is_copy,
    leaves_64_bits,
    member_for,
    member_help,
    printable,
    refined_slot,
    show,
    sized,
    stored,
    temporal,
    wrapped_by,
)
from typethon.web_calls import WebCalls

DISPLAYS: dict[type, str] = {ast.List: "list", ast.Dict: "dict", ast.Set: "set", ast.Tuple: "tuple"}


def displayed(e: ast.expr, expected: Type | None) -> Type | None:
    return member_for(DISPLAYS.get(type(e), called_name(e) or "set"), expected)


def lent_moved(e: ast.expr, defaulted: bool = False) -> CompileError:
    text = source_text(e.func if isinstance(e, ast.Call) else e)
    if defaulted:
        message = f"`{text}` with a default gives the stored value or a default made here, so it cannot be moved"
        help_text = "bind it to a name and read it, copy it with `copy.deepcopy(...)`, or use `setdefault`"
    else:
        message = f"`{text}` lends a value stored elsewhere, as CPython returns the stored object, "
        message += "so it cannot be moved"
        help_text = "bind it to a new name, or copy it with `copy.deepcopy(...)`"
    return error_at(e, Code.MOVE_OUT_OF_BORROW, message, help_only(help_text))


def condition_error(test: ast.expr, t: Type) -> CompileError:
    text = source_text(test)
    message = f"a condition must be a value that can be false, and every {show(t)} is true"
    if isinstance(t, OptT):
        operand = text if isinstance(test, ATOMS) else f"({text})"
        tested = f"{operand} is not None"
        fix = Fix(f"test for None: `{tested}`", Applicability.UNSAFE, (replaced(test, tested),))
        message = f"typethon does not test whether {show(t)} is true"
        return error_at(test, Code.IMPLICIT_TRUTHINESS, message, fix)
    return error_at(test, Code.IMPLICIT_TRUTHINESS, message, help_only("remove the test, or compare the value"))


ATOMS = ast.Name | ast.Attribute | ast.Call | ast.Subscript | ast.Constant
UNSETTLED = "`{name}` is used before a `return` of its own gives its type, so its return type is not known here"
UNSETTLED_FIX = "write its return type after the parameters, or give it a `return` that does not use it first"
UNBUILT = "the return type of `{name}` is needed before the module values are built, so it must be written"
UNBUILT_FIX = help_only("write its return type after the parameters")


class Checker(
    Places,
    Awaits,
    WebCalls,
    NativeCalls,
    SystemCalls,
    FsCalls,
    EnumCalls,
    DataclassCalls,
    SqliteCalls,
    Assignments,
    Narrowing,
    LibraryObjects,
    Loops,
    Generics,
    MethodValues,
    Callee,
    Operators,
    Displays,
    Patterns,
    Statements,
    Dispatch,
    TypedCalls,
):
    constant_values: dict[str, ast.expr]
    constant_types: dict[str, Type]
    declared: dict[ast.expr, Type]
    func: Func | None
    self_type: ClassT | None
    bare_returns: dict[str, ast.Return]
    reading_values: list[ast.ClassDef]

    def __init__(self, module: Module, lowered: Lowered, resolved: Resolved, fresh: Fresh, errors: Diagnostics) -> None:
        self.errors = errors
        self.module = module
        self.exceptions, self.thrown = module.bases(), {}
        self.start_displays()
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
        self.bindings, self.free = resolved.bindings, resolved.free
        self.keyed, self.entered, self.json_calls = lowered.keyed, lowered.entered, {}
        self.taken, self.lifted, self.hinted, self.bound_values = lowered.taken, lowered.lifted, set(), {}
        self.chained, self.matches, self.class_tests = lowered.chained, lowered.matches, lowered.class_tests
        self.otherwise, self.unwrapped, self.lookups, self.prechecked = {}, {}, set(), set()
        self.constructed, self.assembled, self.unpacked = lowered.fields, lowered.assembled, lowered.unpacked
        self.copies, self.lone, self.base_calls = lowered.copies, lowered.lone, set()
        self.lowered, self.type_vars, self.type_args, self.given = lowered, module.type_vars, {}, {}
        self.type_aliases, self.new_types, self.value_reads = module.aliases, module.new_types, {}
        self.start_generics(module)
        self.checked: set[str] = set()
        self.formats: dict[ast.FormattedValue, FormatField] = {}
        self.receivers: set[ast.Call] = set()
        self.frozen: set[ast.Set] = set()
        self.constant_values, self.constant_types, self.declared, self.defaulted = {}, {}, {}, set()
        self.record_nodes, self.records, self.record_defaults, self.resolving = module.records, {}, {}, set()
        self.partial: dict[str, tuple[ast.Name, ast.expr]] = {}
        self.aliases: list[tuple[str, str]] = []
        self.narrowed, self.killed, self.exits = {}, [], []
        self.enums, self.members, self.import_line, self.temporal = (
            module.enums,
            {},
            module.import_line,
            module.temporal,
        )
        self.math, self.copy_module, self.web_sites = module.math, module.copy, []
        self.only_read, self.temporaries, self.row_hints, self.looking, self.poisoned = set(), set(), {}, set(), set()
        self.start_awaits(module)
        self.func, self.self_type, self.loops, self.handling, self.strict, self.initializing = (
            None,
            None,
            0,
            0,
            0,
            False,
        )
        self.bare_returns, self.reading_values = {}, []
        self.start_library()
        self.start_exceptions()
        self.raises, self.catches, self.rewrites, self.truths, self.reflected = {}, {}, {}, {}, set()

    def run(self) -> Program:
        self.known_modes = self.module.modes.size
        self.collect_items()
        self.tried |= {f.name for f in self.funcs.values() if delegates(f) or self.library_template(f)}
        tried = self.tried | {f.name for f in self.special_methods() if self.from_library(f)}
        plain = [f for f in self.funcs.values() if f.node not in self.copies and f.name not in tried]
        self.check_all([*(f for f in plain if f.name == INIT), *(f for f in plain if f.name != INIT)])
        self.report_unsettled()
        self.check_implements()
        self.publish_values()
        if not self.module.executable:
            for func in [f for f in self.funcs.values() if f.node in self.copies and public(f.name)]:
                self.trial(func)
        with self.errors.within():
            self.check_dispatch()
        self.mark_recursive_generators()
        self.check_exports()
        self.funcs = {name: f for name, f in self.funcs.items() if name in self.checked and self.emitted(f)}
        generic = {name for name, c in self.instances.items() if any(map(self.generic_in, c.args))}
        protocols = self.module.markers.protocols
        self.funcs = {name: f for name, f in self.funcs.items() if f.owner not in protocols}
        self.classes = {
            name: c
            for name, c in self.classes.items()
            if name not in self.type_vars and name not in generic and name not in protocols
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
            raises=self.raises,
            catches=self.catches,
            exports=self.module.exports,
            exceptions=self.exceptions,
            thrown=self.thrown,
            postponed=self.module.postponed,
            boxes=self.boxes,
            views=self.views,
            lookups=self.lookups,
            boxings={(c, t) for c, t in self.boxings if c in self.classes and t in self.classes},
            records={name: (t, self.record_defaults[name]) for name, t in self.records.items()},
            copies=self.copies,
            rewrites=self.rewrites,
            truths=self.truths,
            reflected=self.reflected,
            value_reads=self.value_reads,
            json_calls=self.json_calls,
            web_sites=self.web_sites,
            scopes=self.lowered.scopes,
            lent_items=self.lent_items,
            borrowed=self.borrowed,
            bound_values=self.bound_values,
            causes=self.causes,
        )

    def calls_in(self, func: Func) -> list[ast.Call]:
        nodes = list(ast.walk(func.node))
        made = [r[n].call for n in nodes if isinstance(n, ast.expr) for r in (self.rewrites, self.truths) if n in r]
        return [*(n for n in nodes if isinstance(n, ast.Call)), *made]

    def publish_values(self) -> None:
        init = self.funcs.get(INIT)
        if init is not None:
            for name in self.module.values:
                if name in init.vars:
                    init.vars[name].kind = Kind.GLOBAL

    def made_iterators(self, func: Func) -> list[str]:
        targets = [self.calls.get(n) for n in self.calls_in(func)]
        return [t.name for t in targets if isinstance(t, FnDef) and self.funcs[t.name].generator]

    def mark_recursive_generators(self) -> None:
        made = {name: self.made_iterators(f) for name, f in self.funcs.items() if f.generator and name in self.checked}
        for name, targets in made.items():
            reached, stack = set(), list(targets)
            while stack:
                current = stack.pop()
                if current not in reached:
                    reached.add(current)
                    stack += made.get(current, [])
            self.funcs[name].recursive = name in reached

    def settled(self, func: Func, at: ast.AST) -> None:
        if not func.unsettled or self.is_lambda_func(func):
            return
        if self.reads_unbuilt(func):
            raise error_at(at, Code.MISSING_ANNOTATION, UNBUILT.format(name=shown_name(func.name)), UNBUILT_FIX)
        self.check_aside(func)
        if not func.unsettled:
            return
        if func.node in self.errors.broken:
            raise CompileError()
        message = UNSETTLED.format(name=shown_name(func.name))
        raise error_at(at, Code.MISSING_ANNOTATION, message, help_only(UNSETTLED_FIX))

    def reads_unbuilt(self, func: Func) -> bool:
        if INIT not in self.funcs or INIT in self.checked:
            return False
        return any(n.id in self.module.values for n in self.free.get(func.node, []))

    def check_once(self, func: Func) -> None:
        if func.node in self.errors.broken or func.name in self.checked or self.unresolved(func):
            return
        self.checked.add(func.name)
        with self.errors.within(func.node, self.copies.get(func.node)):
            self.check_body(func)

    @contextmanager
    def aside(self) -> Generator[None]:
        names = (
            "func",
            "self_type",
            "loops",
            "handling",
            "partial",
            "aliases",
            "narrowed",
            "killed",
            "exits",
            "declared",
            "poisoned",
            "strict",
            "key_loops",
        )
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
            self.library_specials()
            lifted = [f for name, f in self.funcs.items() if name in self.lifted and name not in self.checked]
            specials = [f for f in self.special_methods() if not self.from_library(f)]
            found = {f.name: f for f in [*self.called_copies(pending), *self.dispatched(), *lifted, *specials]}
            pending = list(found.values())

    def special_methods(self) -> list[Func]:
        return [
            f
            for f in self.funcs.values()
            if f.owner is not None
            and f.name not in self.tried
            and f.name.rpartition(".")[2] in SPECIAL
            and f.name not in self.checked
            and f.node not in self.errors.broken
        ]

    def called_copies(self, funcs: list[Func]) -> list[Func]:
        targets = [self.calls.get(n) for f in funcs for n in self.calls_in(f)]
        called = dict.fromkeys(t.name for t in targets if isinstance(t, FnDef))
        return [self.funcs[name] for name in called if name in self.funcs and name not in self.checked]

    def trial(self, func: Func) -> None:
        errors, before, funcs = self.errors, set(self.checked), dict(self.funcs)
        self.errors = Diagnostics()
        self.errors.shown = errors.shown
        outer, self.trying = self.trying, True
        self.check_all([func])
        self.trying = outer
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
        if node.name not in self.constructed:
            return
        if self.reads_unbuilt(self.funcs[f"{node.name}.__init__"]):
            self.reading_values.append(node)
            return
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
        if self.module.guard and "main" not in self.module.gone:
            with self.errors.within():
                self.check_main()
        self.errors.abort_if_errors()
        self.each_class(self.constructed_fields)
        for node in self.reading_values:
            self.constructor_fields(node)
        self.errors.abort_if_errors()
        for name, bound in self.bounds.items():
            self.classes[name].fields = self.classes[bound].fields
        return self.class_order()

    def plain_class(self, t: Type, node: ast.expr, kind: str = "repr") -> str | None:
        work, seen = [(t, kind)], set()
        while work:
            t, kind = work.pop()
            if isinstance(t, BoxFnT):
                if kind != "eq":
                    return show(t)
                continue
            inner = "eq" if kind == "eq" else "repr"
            work += [(c, kind if isinstance(t, OptT | UnionT) else inner) for c in components(t)]
            if isinstance(t, DynT):
                self.shown_dyn.setdefault((t.name, kind), node)
                if kind == "eq" and self.method_of(t, "__eq__") is not None:
                    self.one_equality(t, node)
                    self.virtual.setdefault((t.name, "__eq__"), node)
            if isinstance(t, ClassT | DynT) and (t.name, kind) not in seen:
                seen.add((t.name, kind))
                if not shown_by_class(self.funcs, self.classes, t.name, kind):
                    return t.name
                if generated_from_fields(self.funcs, t.name, kind):
                    left = self.classes[t.name].uncompared if kind == "eq" else self.classes[t.name].unshown
                    work += [(ft, inner) for fn, ft in self.classes[t.name].fields.items() if fn not in left]
        return None

    def require_shown(self, t: Type, node: ast.expr, code: Code, kind: str = "str") -> None:
        self.reject_path_repr(t, node, code, kind)
        name = self.plain_class(t, node, kind)
        if name is not None:
            fix = None if name.startswith("Callable[") else help_only("add `@dataclass` for a repr")
            raise error_at(node, code, f"cannot show `{name}`: CPython prints its address", fix)

    def constructor_fields(self, node: ast.ClassDef) -> None:
        func = self.funcs[f"{node.name}.__init__"]
        with self.errors.within(func.node):
            self.check_body(func)
            if func.node in self.errors.broken:
                raise CompileError()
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
        options = class_options(node)
        frozen = (options is not None and options.frozen) or (base in self.classes and self.classes[base].frozen)
        left = self.module.markers.abstract.get(node.name, ())
        self.classes[node.name] = Class(
            node.name,
            {},
            node,
            dataclass=options is not None,
            eq=options is None or options.eq,
            base=base,
            frozen=frozen,
            abstract=left,
            thrown=node.name in self.module.thrown.bases,
            typed=node.name in self.module.typed_dicts,
        )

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
        self.partial, self.displays, self.nones = {}, {}, {}
        self.strict, self.poisoned = 0, set()
        self.aliases = []
        self.narrowed = {}
        self.killed = []
        self.exits = []
        inlined = inline_constants(func.node, self.free[func.node], self.constant_values)
        self.declared = {e: self.constant_types[name] for e, name in inlined.items() if name in self.constant_types}
        self.frozen |= frozen_displays(func.node)
        self.close_end(func)
        self.block(func.node.body)
        if func.node not in self.errors.broken:
            self.end_open(func)
            self.close_return(func)
            self.unfilled()
        self.share_mutability(func)
        if isinstance(func.ret, AsyncIterT):
            self.closes_later(func)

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

    def check_name(self, name: str, node: ast.AST, func: Func | None = None) -> None:
        func = func or self.func
        named_here = name in SHADOWED or (name in self.funcs and func is not None)
        free = named_here and shadowable(name, func)
        if named_here and not free and func is not None and func.name != INIT:
            message = (
                f"`{name}` is assigned here, so CPython calls the variable where this function calls `{name}(...)`"
            )
            raise error_at(node, Code.NAME_CONFLICT, message, help_only("choose another variable name"))
        kinds = (self.classes, self.enums, self.record_nodes, self.type_aliases, self.new_types, self.module.systems)
        taken = (name in RESERVED or named_here) and not free
        if taken or any(name in kind for kind in kinds):
            raise already_named(node, name, "variable")

    def current(self) -> Func:
        assert self.func is not None
        return self.func

    def loop(self, body: list[ast.stmt], names: Narrowed | None = None) -> LoopExits:
        stable = self.stable_keys(body)
        self.kill_assigned(body, lent=True)
        self.loops += 1
        self.exits.append(LoopExits())
        end = self.narrowed_block(body, names or {})
        exits = self.exits.pop()
        self.loops -= 1
        self.verify_stable(body, stable, [end, *exits.continues, *exits.breaks])
        self.narrow(stable)
        return exits

    def condition(self, test: ast.expr) -> None:
        if isinstance(test, ast.BoolOp):
            self.tests.add(test)
        self.hinted.add(test)
        t = self.expr(test, BOOL, Mode.READ)
        if t in ZERO_IS_FALSE or sized(t) or (isinstance(t, OptT) and self.tests_presence(t.inner)):
            self.truthy.add(test)
        elif not self.object_truth(test, t) and not self.union_truth(test, t) and t != BOOL:
            raise condition_error(test, t)

    def no_truth_method(self, t: Type) -> bool:
        return all(self.method_of(t, name) is None for name in ("__bool__", "__len__"))

    def tests_presence(self, t: Type) -> bool:
        if isinstance(t, EnumT):
            enum = self.enums[t.name]
            return not enum.mixin or all(enum.values)
        if isinstance(t, ClassT | DynT):
            return self.no_truth_method(t)
        return t in ZERO_IS_FALSE or t == BOOL or sized(t)

    def object_truth(self, test: ast.expr, t: Type) -> bool:
        for name in ("__bool__", "__len__"):
            if self.method_of(t, name) is not None:
                call, _ = self.operator_call(test, name, test, [], t)
                sized_object = name == "__len__"
                self.truths[test] = Rewrite(call, nonzero=sized_object, length=sized_object)
                return True
        return False

    def variable(self, target: ast.Name) -> tuple[Func, Var | None]:
        self.require_known(target)
        func = self.current()
        return func, func.vars.get(self.bindings.key(target))

    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        if use is Mode.INOUT and isinstance(expected, OptT):
            self.kill_paths({self.path_key(e)}, set())
        if use is Mode.READ and isinstance(e, VIEWED):
            self.viewable.add(e)
        t = self.infer(e, self.declared.get(e) if expected is None else expected, use)
        if isinstance(t, IterT) and e not in self.pinned:
            raise error_at(
                e,
                Code.PINNED_ITERATOR,
                "an iterator can only be stored in a variable, looped over with `for` or passed to `next`",
                help_only(PINNED),
            )
        if t in (FILE, BFILE) and e not in self.pinned:
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                FILE_ONLY,
                help_only("read or write it where it is open, and pass the text to other functions"),
            )
        if isinstance(t, CoroT):
            self.unconsumed(e)
        if e in self.lookups and use is Mode.OWN and e not in self.discarded:
            raise lent_moved(e, defaulted_get(e, self.calls))
        self.types[e] = t
        self.uses[e] = use
        t = self.stand_in(e, t, self.member_target(t, expected), use)
        t = refined_slot(e, t, expected)
        return self.json_conversion(e, t, expected, use) or self.coerce(e, t, expected, use)

    def converted(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None:
        exception = self.exception_conversion(e, t, expected, use)
        if exception is not None:
            return exception
        if isinstance(t, EnumT) and use is not Mode.INOUT and self.enums[t.name].stands_for(expected):
            self.value_reads[e] = self.enums[t.name].value_type()
            return self.value_reads[e]
        return None

    def coerce(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type:
        converted = self.converted(e, t, expected, use)
        if converted is not None:
            return converted
        if isinstance(t, ParamT) and isinstance(expected, ClassT | DynT) and self.bounds.get(t.name) == expected.name:
            return expected
        if isinstance(t, ClosureT | BoxFnT) and isinstance(expected, FnT):
            return self.lent_function(e, t, expected)
        if wrapped_by(t, expected) and use is not Mode.INOUT:
            assert isinstance(expected, OptT | UnionT)
            if (use is Mode.READ and not is_copy(t) and self.is_variable_place(e)) or e in self.views:
                self.views[e] = expected
            else:
                self.wraps[e] = expected
            return expected
        if use is Mode.INOUT and defaulted_get(e, self.calls):
            raise error_at(
                e,
                Code.INVALID_INOUT,
                "a change through `get` with a default reaches the stored value only when the key exists",
                help_only("use `setdefault(k, default)`, which stores the default, or bind the result to a name first"),
            )
        if use is Mode.INOUT and not self.is_variable_place(e) and e not in self.lookups:
            if e in self.temporaries:
                return t
            raise error_at(e, Code.INVALID_INOUT, "an inout argument must be a variable, a field or a list element")
        if use is Mode.INOUT:
            self.note_change(e)
        return t

    def infer(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        handler = getattr(self, f"infer_{type(e).__name__}", None)
        if handler is None:
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"unsupported expression `{source_text(e)}`")
        if isinstance(e, ast.List | ast.Dict | ast.Set | ast.Tuple) or empty_set(e):
            expected = displayed(e, self.json_hint(e, expected))
        if expected is None and isinstance(e, ast.List | ast.Dict):
            return self.mixed_display(e, lambda hint: handler(e, hint, use))
        return handler(e, expected, use)

    def infer_Constant(self, e: ast.Constant, expected: Type | None, use: Mode) -> Type:
        if e.value is None and isinstance(expected, OptT):
            return expected
        return NONE if e.value is None and expected == JSONV else self.constant(e)

    def infer_Name(self, e: ast.Name, expected: Type | None, use: Mode) -> Type:
        made = self.function_from(e, expected, use)
        if made is not None:
            return made
        t = self.name_type(e)
        self.unlent(e, t, expected, use)
        if t == EXCEPTION and use is Mode.OWN:
            self.handed.add(self.bindings.key(e))
        return self.moved_whole(e, t, expected) if use is Mode.OWN else t

    def infer_NamedExpr(self, e: ast.NamedExpr, expected: Type | None, use: Mode) -> Type:
        self.assign(e.target, e.value, None)
        self.uses[e.target] = use
        return self.infer_Name(e.target, expected, use)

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
        self.hinted.add(v)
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
        t = self.expr(v.value, None, Mode.READ)
        if temporal(t) and v.format_spec is not None and v.conversion == -1:
            self.temporal_field(v)
            return self.formatted(v)
        spoken = self.enum_text(v.value, t) if v.conversion in (-1, ord("s")) else None
        if spoken is not None:
            v.value = spoken
            t = self.expr(spoken, None, Mode.READ)
        if v.conversion == -1 and isinstance(t, EnumT) and self.enums[t.name].prints_value:
            t = self.held_value(v.value, t)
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
        compound = t not in (*SCALARS, *LIBRARY, EXCEPTION)
        if compound and not printable(t):
            raise error_at(v.value, Code.INVALID_FORMAT, f"an f-string field cannot show {show(t)}")
        self.reject_path_repr(t, v.value, Code.INVALID_FORMAT, "repr" if v.conversion == ord("r") else "str")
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
        text = literal_spec(spec)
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
        if body != orelse and orelse == OptT(body):
            return self.coerce(e.body, body, orelse, use)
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
        if self.is_web_call(e):
            return self.web_call(e, expected)
        if self.is_native_call(e):
            return self.native_call(e)
        for matches, handle in ((self.is_fs_call, self.fs_call), (self.is_dataclass_call, self.dataclass_call)):
            if matches(e):
                return handle(e)
        if self.is_sqlite_call(e):
            return self.sqlite_pack(e)
        self.sqlite_hint(e, expected)
        self.require_concrete(e)
        if use is Mode.READ:
            self.only_read.add(e)
        template = self.generic_called(e)
        return self.call(e) if template is None else self.construct_generic(e, template, expected)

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
        if isinstance(v, bytes):
            return BYTES
        if v is None:
            raise needs_optional(e)
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"unsupported literal `{source_text(e)}`")


def check_types(module: Module, lowered: Lowered, resolved: Resolved, fresh: Fresh, errors: Diagnostics) -> Program:
    return Checker(module, lowered, resolved, fresh, errors).run()
