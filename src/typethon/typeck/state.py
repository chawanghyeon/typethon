import ast
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import InitVar, dataclass, field

from typethon.diagnostics.errors import Diagnostic, Diagnostics, Note, Span
from typethon.lowering.closures import Lifted
from typethon.lowering.lowered import Lowered
from typethon.lowering.patterns import Matched
from typethon.middle.exceptions import Exceptions
from typethon.middle.format_spec import FormatField
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.library import Libraries
from typethon.middle.program import (
    Bindings,
    CallTarget,
    Class,
    DerivedFn,
    Destructure,
    Enumeration,
    Extern,
    ForLoop,
    Fresh,
    Func,
    FunctionValue,
    Gather,
    Keyed,
    Once,
    Param,
    Rewrite,
    Taken,
    Var,
)
from typethon.middle.types import ClassT, DynT, FnT, Kind, Mode, NamedT, OptT, ParamT, Type, UnionT
from typethon.resolve.resolve import Resolved
from typethon.syntax.astutil import write_as
from typethon.typeck.choices import Choices, tables_of
from typethon.validate.module import Module

Narrowed = dict[str, Type]
LaterValue = tuple[ast.expr, ast.expr, int | None]
Pair = tuple[str, str]
ASIDE = (
    "func",
    "self_type",
    "loops",
    "handling",
    "partial",
    "unlearned",
    "early",
    "unbound",
    "aliases",
    "narrowed",
    "killed",
    "exits",
    "endings",
    "declared",
    "poisoned",
    "strict",
    "key_loops",
    "type_args",
)


@dataclass
class LoopExits:
    breaks: list[Narrowed] = field(default_factory=list)
    continues: list[Narrowed] = field(default_factory=list)


@dataclass
class Ending:
    body: list[ast.stmt]
    loops: int
    states: list[Narrowed] = field(default_factory=list)


@dataclass(frozen=True)
class ClassInstance:
    template: str
    args: tuple[Type, ...]
    note: Note | None = None


@dataclass(frozen=True)
class Entries:
    expr: Callable[["FnCtxt", ast.expr, Type | None, Mode], Type]
    coerce: Callable[["FnCtxt", ast.expr, Type, Type | None, Mode], Type]
    condition: Callable[["FnCtxt", ast.expr], None]
    stmt: Callable[["FnCtxt", ast.stmt], None]
    call: Callable[["FnCtxt", ast.Call], Type]
    invoke: Callable[["FnCtxt", ast.Call, Func, list[Param], str], Type]
    class_instance: Callable[["FnCtxt", ast.Subscript], ClassT | DynT]
    check_aside: Callable[["FnCtxt", Func], None]


@dataclass
class KeyUses:
    stored: dict[str, list[tuple[Func, ast.expr]]] = field(default_factory=dict)
    read: dict[str, list[tuple[Func, ast.expr]]] = field(default_factory=dict)


@dataclass
class FnCtxt:
    module: Module
    lowered: Lowered
    resolved: InitVar[Resolved]
    fresh: Fresh
    errors: Diagnostics
    enter: Entries
    reserved: set[str]
    shadowed: set[str]

    libraries: Libraries = field(init=False)
    exceptions: Exceptions = field(init=False)
    enums: dict[str, Enumeration] = field(init=False)
    record_nodes: dict[str, ast.ClassDef] = field(init=False)
    type_vars: dict[str, ast.Assign] = field(init=False)
    type_aliases: dict[str, ast.expr] = field(init=False)
    new_types: dict[str, ast.Call] = field(init=False)
    generic_classes: dict[str, tuple[str, ...]] = field(init=False)
    async_entry: bool = field(init=False)
    copy_module: bool = field(init=False)
    bindings: Bindings = field(init=False)
    free: dict[ast.FunctionDef, list[ast.Name]] = field(init=False)
    keyed: dict[ast.Call, Keyed] = field(init=False)
    entered: set[ast.Subscript] = field(init=False)
    taken: dict[str, Taken] = field(init=False)
    lifted: dict[str, Lifted] = field(init=False)
    chained: dict[str, ast.Assign] = field(init=False)
    matches: dict[ast.If, Matched] = field(init=False)
    class_tests: set[ast.Call] = field(init=False)
    constructed: dict[str, list[str]] = field(init=False)
    assembled: set[ast.Call] = field(init=False)
    unpacked: set[ast.Assign] = field(init=False)
    copies: dict[ast.FunctionDef, Note] = field(init=False)
    lone: set[ast.expr] = field(init=False)
    truncated: set[ast.FormattedValue] = field(init=False)
    lent_tables: set[int] = field(init=False)

    classes: dict[str, Class] = field(default_factory=dict)
    funcs: dict[str, Func] = field(default_factory=dict)
    class_nodes: list[ast.ClassDef] = field(init=False)
    instances: dict[str, ClassInstance] = field(init=False)
    class_args: dict[str, dict[str, Type]] = field(init=False)
    bounds: dict[str, str] = field(default_factory=dict)
    unsigned: list[tuple[str, Type, ast.AST]] | None = field(default_factory=list)
    depths: dict[str, int] = field(default_factory=dict)
    phases: list[Callable[["FnCtxt", ast.ClassDef], None]] = field(default_factory=list)
    phase_class: str | None = None
    open_names: set[str] = field(default_factory=set)
    members: dict[ast.Attribute, int] = field(default_factory=dict)
    records: dict[str, NamedT] = field(default_factory=dict)
    loose: dict[str, Func] = field(default_factory=dict)
    loose_records: dict[tuple[str, str], ast.AnnAssign] = field(default_factory=dict)
    record_defaults: dict[str, list[ast.expr | None]] = field(default_factory=dict)
    resolving: set[str] = field(default_factory=set)
    constant_values: dict[str, ast.expr] = field(default_factory=dict)
    constant_types: dict[str, Type] = field(default_factory=dict)
    reading_values: list[ast.ClassDef] = field(default_factory=list)

    checked: set[str] = field(default_factory=set)
    followed: set[str] = field(default_factory=set)
    tried: set[str] = field(default_factory=set)
    trying: set[str] | None = None
    choices: Choices = field(default_factory=Choices)
    unended: dict[Pair, str] = field(default_factory=dict)
    doubted: dict[Span, str] = field(default_factory=dict)
    bare_returns: dict[str, ast.Return] = field(default_factory=dict)
    empty_returns: dict[str, ast.expr] = field(default_factory=dict)
    retyped: set[tuple[str, str]] = field(default_factory=set)
    passed_types: dict[Span, list[Type]] = field(default_factory=dict)
    passed_empties: dict[Span, list[Type]] = field(default_factory=dict)
    guessed: dict[Span, Type] = field(default_factory=dict)
    early_guesses: set[Span] = field(default_factory=set)
    early_floats: dict[Span, Type] = field(default_factory=dict)
    exchanged: dict[ast.Assign, Narrowed] = field(default_factory=dict)
    float_fields: set[tuple[str, str]] | None = None
    lambda_tables: dict[Span, FunctionValue] = field(default_factory=dict)
    bare_given: dict[Span, list[Type | Span | None]] = field(default_factory=dict)
    widened: dict[ast.expr, Type] = field(default_factory=dict)
    tables: dict[str, list[Type]] = field(default_factory=dict)
    started: dict[Span, ast.expr] = field(default_factory=dict)
    open_results: dict[str, tuple[Type, ...]] = field(default_factory=dict)
    given_values: dict[str, list[Type | None]] = field(default_factory=dict)
    exported: dict[str, tuple[Type, ast.expr]] = field(default_factory=dict)
    looking: set[str] = field(default_factory=set)
    key_uses: KeyUses | None = None

    func: Func | None = None
    self_type: ClassT | None = None
    type_args: dict[str, Type] = field(default_factory=dict)
    given: dict[str, Type] = field(default_factory=dict)
    declared: dict[ast.expr, Type] = field(default_factory=dict)
    inlined: dict[ast.FunctionDef, dict[ast.expr, str]] = field(default_factory=dict)
    loops: int = 0
    probing: bool = False
    handling: int = 0
    strict: int = 0
    in_tuple: int = 0
    initializing: bool = False
    exits: list[LoopExits] = field(default_factory=list)
    endings: list[Ending] = field(default_factory=list)
    narrowed: Narrowed = field(default_factory=dict)
    killed: list[set[str]] = field(default_factory=list)
    poisoned: set[str] = field(default_factory=set)
    failed: set[ast.stmt | None] = field(default_factory=set)
    partial: dict[str, tuple[ast.Name, ast.expr]] = field(default_factory=dict)
    early: dict[str, ast.Name] = field(default_factory=dict)
    sought: dict[str, dict[str, type]] = field(default_factory=dict)
    filled_inside: dict[tuple[str, str], Type] = field(default_factory=dict)
    unbound: dict[ast.Call, tuple[str, dict[str, Type]]] = field(default_factory=dict)
    displays: dict[str, ast.Dict] = field(default_factory=dict)
    nones: dict[str, ast.expr] = field(default_factory=dict)
    unlearned: dict[str, LaterValue] = field(default_factory=dict)
    aliases: list[Pair] = field(default_factory=list)
    key_loops: list[Pair] = field(default_factory=list)

    types: dict[ast.expr, Type] = field(default_factory=dict)
    uses: dict[ast.expr, Mode] = field(default_factory=dict)
    calls: dict[ast.Call, CallTarget] = field(default_factory=dict)
    arguments: dict[ast.Call, list[ast.expr]] = field(default_factory=dict)
    hints: dict[ast.expr, Type | None] = field(default_factory=dict)
    receivers: set[ast.Call] = field(default_factory=set)
    defaulted: set[ast.Name] = field(default_factory=set)
    temporaries: set[ast.expr] = field(default_factory=set)
    base_calls: set[ast.expr] = field(default_factory=set)
    bound_values: dict[ast.expr, FunctionValue] = field(default_factory=dict)
    rewrites: dict[ast.expr, Rewrite] = field(default_factory=dict)
    truths: dict[ast.expr, Rewrite] = field(default_factory=dict)
    reflected: set[ast.Call] = field(default_factory=set)
    once: dict[ast.stmt | ast.expr, Once] = field(default_factory=dict)
    lookups: set[ast.expr] = field(default_factory=set)
    given_back: set[ast.expr] = field(default_factory=set)
    only_read: set[ast.expr] = field(default_factory=set)
    prechecked: set[ast.expr] = field(default_factory=set)
    pinned: set[ast.expr] = field(default_factory=set)
    frozen: set[ast.Set] = field(default_factory=set)
    truthy: set[ast.expr] = field(default_factory=set)
    tests: set[ast.BoolOp] = field(default_factory=set)
    hinted: set[ast.expr] = field(default_factory=set)
    mixed: set[ast.expr] = field(default_factory=set)
    as_base: set[ast.expr] = field(default_factory=set)
    formats: dict[ast.FormattedValue, FormatField] = field(default_factory=dict)
    tuple_indexes: dict[ast.Attribute | ast.Subscript, int] = field(default_factory=dict)
    tuple_slices: dict[ast.Subscript, tuple[int, ...]] = field(default_factory=dict)
    fresh_subscripts: set[ast.Subscript] = field(default_factory=set)
    recut: set[ast.expr] = field(default_factory=set)
    refilters: dict[ast.expr, ast.expr] = field(default_factory=dict)
    destructures: dict[ast.Assign, Destructure] = field(default_factory=dict)
    for_loops: dict[ast.For, ForLoop] = field(default_factory=dict)
    delegated: ast.expr | None = None
    wraps: dict[ast.expr, OptT | UnionT] = field(default_factory=dict)
    unwrapped: dict[ast.expr, Type] = field(default_factory=dict)
    absent: set[ast.expr] = field(default_factory=set)
    refilled: set[ast.expr] = field(default_factory=set)
    nothing: set[ast.expr] = field(default_factory=set)
    otherwise: dict[ast.If, Narrowed] = field(default_factory=dict)
    never: set[ast.expr] = field(default_factory=set)

    consumed: set[ast.expr] = field(default_factory=set)
    unpackable: set[ast.expr] = field(default_factory=set)
    at_most: dict[ast.expr, int] = field(default_factory=dict)
    discarded: set[ast.expr] = field(default_factory=set)
    grown: set[ast.expr] = field(default_factory=set)

    raises: dict[ast.Raise, tuple[str, ast.expr | None]] = field(default_factory=dict)
    thrown: dict[ast.Raise, str] = field(default_factory=dict)
    causes: dict[ast.Raise, ast.expr | None] = field(default_factory=dict)
    guards: dict[ast.ExceptHandler, ast.Call] = field(default_factory=dict)
    crossed: dict[Type, ast.expr] = field(default_factory=dict)
    catches: dict[ast.ExceptHandler, tuple[str, ...]] = field(default_factory=dict)
    handed: dict[str, list[ast.expr]] = field(default_factory=dict)
    noted: dict[str, list[ast.Call]] = field(default_factory=dict)

    comprehensions: dict[ast.expr, tuple[str, ast.stmt, Gather]] = field(default_factory=dict)
    generators: dict[ast.GeneratorExp, Gather] = field(default_factory=dict)
    collected: dict[str, Type | None] = field(default_factory=dict)
    viewable: set[ast.expr] = field(default_factory=set)
    lenders: set[str] = field(default_factory=set)
    lending: set[ast.expr] = field(default_factory=set)
    lent_places: set[ast.expr] = field(default_factory=set)
    lent_items: set[ast.expr] = field(default_factory=set)
    taken_slices: set[ast.expr] = field(default_factory=set)
    lent_gathers: set[str] = field(default_factory=set)
    taken_once: dict[str, tuple[set[str], ast.expr]] = field(default_factory=dict)

    boxes: dict[ast.expr, DynT] = field(default_factory=dict)
    views: dict[ast.expr, OptT | DynT | UnionT | FnT] = field(default_factory=dict)
    boxings: set[Pair] = field(default_factory=set)
    upcasts: dict[Pair, ast.expr] = field(default_factory=dict)
    stored_protocols: set[str] = field(default_factory=set)
    downcasts: dict[Pair, ast.expr] = field(default_factory=dict)
    virtual: dict[Pair, ast.expr] = field(default_factory=dict)
    named_methods: dict[ast.expr, tuple[str, str, str]] = field(default_factory=dict)
    shown_dyn: dict[Pair, ast.expr] = field(default_factory=dict)
    shown_classes: set[str] = field(default_factory=set)
    whole_given: dict[Span, str] = field(default_factory=dict)
    held_checks: dict[tuple[str, ast.expr], Callable[[str], None]] = field(default_factory=dict)
    shown_with: dict[tuple[str, ast.expr], Func | None] = field(default_factory=dict)
    unusable: dict[str, Diagnostic] = field(default_factory=dict)
    instance_tests: dict[ast.expr, tuple[Narrowed, Narrowed]] = field(default_factory=dict)
    known: dict[ast.expr, str] = field(default_factory=dict)

    json_calls: dict[ast.expr, Intrinsic | Extern | DerivedFn] = field(default_factory=dict)
    value_reads: dict[ast.expr, Type] = field(default_factory=dict)
    kept: dict[ast.expr, tuple[str, ...]] = field(default_factory=dict)
    scanned: set[ast.AST] = field(default_factory=set)
    whole: set[ast.expr] = field(default_factory=set)
    opened_reads: set[ast.expr] = field(default_factory=set)
    tested_objects: set[ast.expr] = field(default_factory=set)
    shown: set[ast.expr] = field(default_factory=set)
    any_copied: list[tuple[ast.expr, bool]] = field(default_factory=list)
    taken_in: set[ast.expr] = field(default_factory=set)

    def __post_init__(self, resolved: Resolved) -> None:
        self.read_module(self.module)
        self.read_lowered(self.lowered)
        self.bindings, self.free = resolved.bindings, resolved.free
        self.lent_tables = tables_of(self.module, self.lowered, resolved)

    def read_module(self, module: Module) -> None:
        self.libraries, self.exceptions, self.enums = module.libraries, module.bases(), module.enums
        self.record_nodes, self.type_vars = module.records, module.type_vars
        self.type_aliases, self.new_types = module.aliases, module.new_types
        self.async_entry, self.copy_module = module.async_entry, "copy" in module.imported
        self.class_nodes, self.generic_classes = list(module.classes), module.generic_classes
        params = {name: tuple(map(ParamT, given)) for name, given in module.generic_classes.items()}
        self.instances = {name: ClassInstance(name, given) for name, given in params.items()}
        self.class_args = {n: dict(zip(module.generic_classes[n], given, strict=True)) for n, given in params.items()}

    def read_lowered(self, lowered: Lowered) -> None:
        self.keyed, self.entered = lowered.keyed, lowered.entered
        self.taken, self.lifted = lowered.taken, lowered.lifted
        self.chained, self.matches, self.class_tests = lowered.chained, lowered.matches, lowered.class_tests
        self.constructed, self.assembled, self.unpacked = lowered.fields, lowered.assembled, lowered.unpacked
        self.copies, self.lone, self.truncated = lowered.copies, lowered.lone, lowered.truncated

    def current(self) -> Func:
        assert self.func is not None
        return self.func

    def define_local(self, name: str, t: Type, spelling: str, kind: Kind = Kind.LOCAL) -> None:
        self.current().vars[name] = Var(kind, t, spelling)

    @contextmanager
    def aside(self) -> Generator[None]:
        saved = {name: getattr(self, name) for name in ASIDE}
        try:
            yield
        finally:
            for name, value in saved.items():
                setattr(self, name, value)


def written_as(cx: FnCtxt, e: ast.expr, made: ast.expr, expected: Type | None) -> Type:
    write_as(made, e)
    t = cx.enter.expr(cx, made, expected, Mode.OWN)
    cx.rewrites[e] = Rewrite(made)
    return t
