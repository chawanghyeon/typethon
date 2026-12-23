import ast
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, Fix, Note, Span
from typethon.lowering.closures import Lifted
from typethon.lowering.lower import Lowered, Matched
from typethon.middle.format_spec import FormatField
from typethon.middle.library import Distinct, Libraries
from typethon.middle.natives import Native
from typethon.middle.program import (
    Bindings,
    CallTarget,
    Class,
    DerivedFn,
    Destructure,
    Enumeration,
    Extern,
    Fresh,
    Func,
    FunctionValue,
    Gather,
    Intrinsic,
    Keyed,
    Once,
    Param,
    Rewrite,
    Taken,
    Var,
)
from typethon.middle.typed_keys import TypedDecl
from typethon.middle.types import (
    STR,
    AsyncIterT,
    ClassT,
    DictT,
    DynT,
    EnumT,
    Kind,
    ListT,
    Mode,
    NamedT,
    TaskT,
    Type,
)
from typethon.typeck.choices import Choices
from typethon.validate.syntax import Module

Narrowed = dict[str, Type]
R = TypeVar("R")


@dataclass
class LoopExits:
    breaks: list[Narrowed] = field(default_factory=list)
    continues: list[Narrowed] = field(default_factory=list)


@dataclass(frozen=True)
class ClassInstance:
    template: str
    args: tuple[Type, ...]
    note: Note | None = None


class CheckContext(ABC):
    module: Module
    errors: Diagnostics
    copies: dict[ast.FunctionDef, Note]
    poisoned: set[str]
    strict: int
    known_modes: int
    passed_types: dict[Span, list[Type]]
    tables: dict[str, Type]
    choices: Choices
    partial: dict[str, tuple[ast.Name, ast.expr]]
    defaulted: set[ast.Name]
    classes: dict[str, Class]
    enums: dict[str, Enumeration]
    members: dict[ast.Attribute, int]
    funcs: dict[str, Func]
    exceptions: dict[str, str]
    bindings: Bindings
    keyed: dict[ast.Call, Keyed]
    entered: set[ast.Subscript]
    boxings: set[tuple[str, str]]
    handed: set[str]
    noted: dict[str, ast.Call]
    raises: dict[ast.Raise, tuple[str, ast.expr | None]]
    thrown: dict[ast.Raise, str]
    causes: dict[ast.Raise, ast.expr | None]
    handling: int
    comprehensions: dict[ast.expr, tuple[str, ast.stmt, Gather]]
    viewable: set[ast.expr]
    displays: dict[str, ast.Dict]
    lenders: set[str]
    lending: set[ast.expr]
    taken_once: dict[str, str]
    looking: set[str]
    lent_items: set[ast.expr]
    only_read: set[ast.Call]
    lent_gathers: set[str]
    collected: dict[str, Type | None]
    generators: dict[ast.GeneratorExp, Gather]
    pinned: set[ast.expr]
    prechecked: set[ast.expr]
    lifted: dict[str, Lifted]
    bound_values: dict[ast.expr, FunctionValue]
    type_vars: dict[str, ast.Assign]
    type_aliases: dict[str, ast.expr]
    new_types: dict[str, ast.Call]
    value_reads: dict[ast.expr, Type]
    json_calls: dict[ast.expr, Intrinsic | Extern | DerivedFn]
    hinted: set[ast.expr]
    bounds: dict[str, str]
    generic_classes: dict[str, tuple[str, ...]]
    instances: dict[str, ClassInstance]
    class_args: dict[str, dict[str, Type]]
    class_nodes: list[ast.ClassDef]
    phases: list[Callable[[ast.ClassDef], None]]
    type_args: dict[str, Type]
    fresh: Fresh
    taken: dict[str, Taken]
    assembled: set[ast.Call]
    base_calls: set[ast.expr]
    unpacked: set[ast.Assign]
    types: dict[ast.expr, Type]
    uses: dict[ast.expr, Mode]
    destructures: dict[ast.Assign, Destructure]
    chained: dict[str, ast.Assign]
    loops: int
    exits: list[LoopExits]
    catches: dict[ast.ExceptHandler, tuple[str, ...]]
    matches: dict[ast.If, Matched]
    narrowed: Narrowed
    unwrapped: dict[ast.expr, Type]
    otherwise: dict[ast.If, Narrowed]
    record_nodes: dict[str, ast.ClassDef]
    resolving: set[str]
    records: dict[str, NamedT]
    record_defaults: dict[str, list[ast.expr | None]]
    tuple_indexes: dict[ast.Attribute | ast.Subscript, int]
    temporal: frozenset[str]
    tuple_slices: dict[ast.Subscript, tuple[int, ...]]
    calls: dict[ast.Call, CallTarget]
    arguments: dict[ast.Call, list[ast.expr]]
    hints: dict[ast.Call, Type | None]
    receivers: set[ast.Call]
    rewrites: dict[ast.expr, Rewrite]
    truths: dict[ast.expr, Rewrite]
    reflected: set[ast.Call]
    once: dict[ast.stmt | ast.expr, Once]
    consumed: set[ast.expr]
    unpackable: set[ast.expr]
    only_read: set[ast.expr]
    lookups: set[ast.expr]
    temporaries: set[ast.expr]
    discarded: set[ast.expr]
    async_entry: bool
    initializing: bool
    bare_returns: dict[str, ast.Return]
    lone: set[ast.expr]
    lowered: Lowered
    formats: dict[ast.FormattedValue, FormatField]
    opened_reads: set[ast.expr]
    instance_tests: dict[ast.expr, tuple[Narrowed, Narrowed]]
    never: set[ast.expr]
    unended: dict[tuple[str, str], str]
    open_names: set[str]
    checked: set[str]

    @abstractmethod
    def require_ending(self, e: ast.expr, t: Type, expected: Type | None) -> None: ...

    @abstractmethod
    def refuse_return(self, func: Func, s: ast.Return) -> None: ...

    @abstractmethod
    def result_without_value(self, func: Func) -> Type: ...

    @abstractmethod
    def returning(self, func: Func, t: Type) -> Type: ...

    @abstractmethod
    def target_function(self, e: ast.expr | None) -> str | None: ...

    @abstractmethod
    def note_unended(self, body: list[ast.stmt], other: Narrowed | None) -> None: ...

    @abstractmethod
    def doubt(self, e: ast.expr, key: str) -> None: ...

    @abstractmethod
    def advised(self, e: CompileError) -> CompileError: ...

    @abstractmethod
    def temporal_field(self, v: ast.FormattedValue) -> None: ...

    @abstractmethod
    def method_of(self, t: Type, name: str) -> Func | None: ...

    @abstractmethod
    def operator_call(
        self, e: ast.expr, name: str, base: ast.expr, args: list[ast.expr], recv: Type
    ) -> tuple[ast.Call, Type]: ...

    @abstractmethod
    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type: ...

    @abstractmethod
    def record_type(self, name: str) -> NamedT: ...

    @abstractmethod
    def named_type(self, name: str) -> Type | None: ...

    @abstractmethod
    def union_type(self, node: ast.expr, members: list[Type], none: bool) -> Type: ...

    @abstractmethod
    def spawned(self, e: ast.Call, what: str) -> list[Type]: ...

    @abstractmethod
    def waited(self, operand: ast.expr) -> Type: ...

    @abstractmethod
    def task_call(self, e: ast.Call, f: ast.Attribute, t: TaskT) -> Type: ...

    @abstractmethod
    def call_attribute(self, e: ast.Call, f: ast.Attribute) -> Type: ...

    @abstractmethod
    def async_iter_call(self, e: ast.Call, f: ast.Attribute, t: AsyncIterT) -> Type: ...

    @abstractmethod
    def anext_call(self, e: ast.Call) -> Type: ...

    @abstractmethod
    def closes_later(self, func: Func) -> None: ...

    @abstractmethod
    def unconsumed(self, e: ast.expr) -> None: ...

    @abstractmethod
    def bind(self, e: ast.Call, params: list[tuple[str, ast.expr | None]], what: str) -> None: ...

    @abstractmethod
    @abstractmethod
    def next_item(self, e: ast.Call) -> Type: ...

    @abstractmethod
    def throw_item(self, e: ast.Call) -> Type: ...

    @abstractmethod
    def local_call(self, e: ast.Call, name: str) -> Type | None: ...

    @abstractmethod
    def call_expression(self, e: ast.Call) -> Type: ...

    @abstractmethod
    def stored_function(self, recv: Type, attr: str) -> bool: ...

    @abstractmethod
    def call_field(self, e: ast.Call, f: ast.Attribute) -> Type: ...

    @abstractmethod
    def invoke(self, e: ast.Call, callee: Func, params: list[Param], what: str) -> Type: ...

    @abstractmethod
    def bind_call(self, e: ast.Call, params: list[Param], what: str) -> list[ast.expr]: ...

    @abstractmethod
    def arity(self, e: ast.Call, given: list[ast.expr], count: int | tuple[int, ...], what: str) -> None: ...

    @abstractmethod
    def check_aside(self, func: Func) -> None: ...

    @abstractmethod
    def settled(self, func: Func, at: ast.AST) -> None: ...

    @abstractmethod
    def visible(self, e: ast.Name) -> Var | None: ...

    @abstractmethod
    def module_value(self, e: ast.Name) -> Var | None: ...

    @abstractmethod
    def lambda_return(self, e: FunctionValue, params: tuple[Type, ...]) -> Type: ...

    @abstractmethod
    def function_from(self, e: ast.expr, expected: Type | None, use: Mode) -> Type | None: ...

    @abstractmethod
    def called(self, e: ast.Call, callee: Func) -> Type: ...

    @abstractmethod
    def report_pending(self) -> None: ...

    @abstractmethod
    def unresolved(self, func: Func) -> bool: ...

    @abstractmethod
    def learn_later_calls(self, s: ast.stmt) -> None: ...

    @abstractmethod
    def unbuilt(self, name: str) -> bool: ...

    @abstractmethod
    def report_results(self) -> None: ...

    @abstractmethod
    def generic_in(self, t: Type) -> bool: ...

    @abstractmethod
    def report_fields(self) -> None: ...

    @abstractmethod
    def reduced_item(self, node: ast.AST, name: str, t: Type) -> None: ...

    @abstractmethod
    def call_generic(self, e: ast.Call, generic: Func, params: list[Param]) -> Type: ...

    @abstractmethod
    def not_type_var(self, node: ast.Name) -> None: ...

    @abstractmethod
    def defined(self, name: str, captures: list[ast.expr]) -> Func: ...

    @abstractmethod
    def coerce(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type: ...

    @abstractmethod
    def args(self, e: ast.Call, expected: list[tuple[Type | None, Mode]], what: str) -> list[Type]: ...

    @abstractmethod
    def typed_argument(self, a: ast.expr, t: Type | None, mode: Mode, i: int, what: str) -> Type: ...

    @abstractmethod
    def static_owner(self, base: ast.expr) -> tuple[str | None, Var | None]: ...

    @abstractmethod
    def each_branch(self, e: ast.IfExp, visit: Callable[[ast.expr], R]) -> list[R]: ...

    @abstractmethod
    def read_as(self, value: ast.expr, t: Type) -> Type: ...

    @abstractmethod
    def copy_borrowed(self, e: ast.Call, init: Func | None) -> None: ...

    @abstractmethod
    def narrow(self, names: Narrowed) -> None: ...

    @abstractmethod
    def mixed_display(self, e: ast.expr, infer: Callable[[Type | None], Type]) -> Type: ...

    @abstractmethod
    def loosen(self, e: ast.expr) -> None: ...

    @abstractmethod
    def loosened(self, e: ast.expr) -> bool: ...

    @abstractmethod
    def lends(self, value: ast.expr) -> bool: ...

    @abstractmethod
    def gathers_lent(self, value: ast.expr) -> bool: ...

    @abstractmethod
    def view_return(self, func: Func, value: ast.expr, ret: Type) -> Type: ...

    @abstractmethod
    def lendable(self, value: ast.expr) -> ast.expr: ...

    @abstractmethod
    def lendable_part(self, value: ast.expr) -> bool: ...

    @abstractmethod
    def learn_ahead(self, name: str) -> None: ...

    @abstractmethod
    def called_function(self, value: ast.expr) -> Func | None: ...

    @abstractmethod
    def passed(self, a: ast.expr, p: Param) -> Mode: ...

    @abstractmethod
    def getter(self, e: ast.expr, base: Type) -> Func | None: ...

    @abstractmethod
    def rewrite_as(self, e: ast.expr, rewrite: Rewrite) -> Type: ...

    @abstractmethod
    def read_args(self, e: ast.Call, name: str, signature: tuple[Sequence[Type | None], Type]) -> Type: ...

    @abstractmethod
    def joined(self, e: ast.Call, text: Type) -> Type: ...

    @abstractmethod
    def split(self, e: ast.Call, name: str, text: Type) -> Type: ...

    @abstractmethod
    def splitlines(self, e: ast.Call, text: Type = STR) -> Type: ...

    @abstractmethod
    def keyword_values(
        self, e: ast.Call, names: list[str], what: str, positional: int | None = None
    ) -> dict[str, ast.expr]: ...

    @abstractmethod
    def number_attribute(self, e: ast.Attribute, base: Type) -> Type | None: ...

    @abstractmethod
    def call(self, e: ast.Call) -> Type: ...

    @abstractmethod
    def called_instead(self, e: ast.Call, callee: Func, args: list[ast.expr], what: str) -> Type: ...

    @abstractmethod
    def read_again(self, place: ast.expr) -> ast.expr: ...

    @abstractmethod
    def module_path(self, f: ast.Attribute) -> str | None: ...

    @abstractmethod
    def module_call(self, e: ast.Call, f: ast.Attribute, path: str) -> Type: ...

    @abstractmethod
    def builtin(self, e: ast.Call, name: str) -> Type: ...

    @abstractmethod
    def settle_names(self, node: ast.FunctionDef) -> None: ...

    @abstractmethod
    def caught_object(self, e: ast.expr) -> bool: ...

    @abstractmethod
    def stored_type(self, e: ast.Attribute | ast.Subscript, base: Type) -> Type: ...

    @abstractmethod
    def copy_fix(self, call: ast.expr, hint: str) -> Fix: ...

    @abstractmethod
    @abstractmethod
    def no_truth_method(self, t: Type) -> bool: ...

    @abstractmethod
    def first_owned(self, e: ast.Call) -> Type: ...

    @abstractmethod
    def extern(self, e: ast.Call, found: Native) -> Type: ...

    @abstractmethod
    def rewritten_call(self, e: ast.expr, call: ast.Call) -> Type: ...

    @abstractmethod
    def read_all(self, e: ast.Call, params: Iterable[Type], what: str) -> None: ...

    @abstractmethod
    def loopable(self, t: Type) -> bool: ...

    @abstractmethod
    def listed_over(self, source: ast.expr, t: Type, name: str) -> ast.ListComp: ...

    @abstractmethod
    def zone_attribute(self, e: ast.Attribute) -> Type: ...

    @abstractmethod
    def sort_order(self, e: ast.Call, items: Type, what: str, operands: list[ast.expr]) -> None: ...

    @abstractmethod
    def receive(self, base: ast.expr, recv: Type, use: Mode) -> None: ...

    @abstractmethod
    def prepare_arguments(self, e: ast.Call, callee: Func) -> None: ...

    libraries: Libraries

    @abstractmethod
    def library_method(self, e: ast.Call, name: str, recv: Type, callee: Func | None) -> Type | None: ...

    @abstractmethod
    def library_call(self, e: ast.Call, name: str) -> Type | None: ...

    @abstractmethod
    def check_match(self, matched: Matched) -> None: ...

    @abstractmethod
    def declare(self, func: Func, node: ast.Name | ast.arg, kind: Kind, t: Type) -> None: ...

    @abstractmethod
    def writable_place(self, target: ast.expr) -> Type: ...

    @abstractmethod
    def fill(self, name: str, t: Type) -> None: ...

    @abstractmethod
    def fill_dict(self, target: ast.Subscript, name: str, value: ast.expr) -> None: ...

    @abstractmethod
    def condition(self, test: ast.expr) -> None: ...

    @abstractmethod
    def place_type(self, e: ast.expr) -> Type: ...

    @abstractmethod
    def changed(self, target: ast.Subscript) -> Type: ...

    @abstractmethod
    def named_variable(self, value: ast.expr) -> Var | None: ...

    @abstractmethod
    def one_equality(self, t: Type, node: ast.expr) -> None: ...

    @abstractmethod
    def owner_type(self, e: ast.expr) -> Type | None: ...

    @abstractmethod
    def read_caught(self, caught: ast.expr) -> None: ...

    @abstractmethod
    def lineage(self, name: str) -> list[str]: ...

    @abstractmethod
    def slice_target(self, target: ast.Subscript) -> ListT: ...

    @abstractmethod
    def slice_bounds(self, part: ast.expr, kind: str) -> None: ...

    @abstractmethod
    def is_variable_place(self, e: ast.expr) -> bool: ...

    @abstractmethod
    def base_type(self, base: ast.expr) -> Type: ...

    @abstractmethod
    def variant(self, e: ast.Call, callee: Func) -> Func: ...

    @abstractmethod
    def typed_decl(self, t: Type | None) -> TypedDecl | None: ...

    @abstractmethod
    def typed_key(self, e: ast.Subscript, base: Type, decl: TypedDecl) -> Type: ...

    @abstractmethod
    def typed_read(self, e: ast.Attribute, base: Type, t: Type) -> Type: ...

    @abstractmethod
    def set_through(
        self, target: ast.Subscript, base: Type, name: str, given: list[ast.expr], reflected: bool = False
    ) -> None: ...

    @abstractmethod
    def typed_augmented(self, target: ast.expr) -> None: ...

    @abstractmethod
    def typed_store(self, target: ast.Subscript, base: Type, decl: TypedDecl, value: ast.expr) -> bool: ...

    @abstractmethod
    def typed_delete(self, target: ast.Subscript, decl: TypedDecl) -> None: ...

    @abstractmethod
    def typed_display(self, e: ast.Dict, expected: Type | None, use: Mode) -> Type | None: ...

    @abstractmethod
    def typed_method(self, e: ast.Call, f: ast.Attribute, recv: Type) -> Type | None: ...

    @abstractmethod
    def typed_narrowing(self, test: ast.expr) -> tuple[Narrowed, Narrowed] | None: ...

    @abstractmethod
    def typed_hint(self, got: Type, wanted: Type) -> Fix | None: ...

    key_loops: list[tuple[str, str]]

    @abstractmethod
    def trial(self, func: Func) -> None: ...

    @abstractmethod
    def special_methods(self) -> list[Func]: ...

    @abstractmethod
    def held_by_library(self, e: ast.expr) -> ast.expr: ...

    @abstractmethod
    def can_lend(self, name: str, node: ast.AST) -> bool: ...

    @abstractmethod
    def held_items(self, e: ast.expr) -> ast.expr: ...

    @abstractmethod
    def looping_keys(self, s: ast.For) -> tuple[str, str] | None: ...

    @abstractmethod
    def keyed_by_loop(self, e: ast.Subscript) -> ast.expr: ...

    @abstractmethod
    def iterated(self, it: ast.expr) -> Type: ...

    @abstractmethod
    def variable_place(self, e: ast.expr) -> Type | None: ...

    @abstractmethod
    def assigned(self, e: ast.expr) -> bool: ...

    @abstractmethod
    def unnarrowed(self, e: ast.expr) -> Type: ...

    @abstractmethod
    def path_key(self, e: ast.expr) -> str | None: ...

    @abstractmethod
    def kill_paths(self, changed: set[str | None], lent: set[str | None]) -> None: ...

    @abstractmethod
    def require_same_target(self, target: ast.expr, value: ast.expr) -> None: ...

    @abstractmethod
    def is_among(self, name: ast.Name, others: list[ast.Name]) -> bool: ...

    @abstractmethod
    def gives_another(self, name: ast.Name, value: ast.expr) -> bool: ...

    @abstractmethod
    def from_library(self, func: Func) -> bool: ...

    @abstractmethod
    def library_type(self, t: Type | None) -> bool: ...

    @abstractmethod
    def narrowed_type(self, e: ast.Name | ast.Attribute, t: Type) -> Type: ...

    @abstractmethod
    def current(self) -> Func: ...

    @abstractmethod
    def require_known(self, e: ast.Name) -> None: ...

    @abstractmethod
    def recover(self, e: CompileError) -> None: ...

    @abstractmethod
    def poison(self, s: ast.AST) -> None: ...

    @abstractmethod
    def check_name(self, name: str, node: ast.AST, func: Func | None = None) -> None: ...

    @abstractmethod
    def loop(self, body: list[ast.stmt], names: Narrowed | None = None) -> LoopExits: ...

    @abstractmethod
    def after_loop(self, s: ast.While, end: Narrowed | None, exits: LoopExits) -> None: ...

    @abstractmethod
    def block(self, body: list[ast.stmt]) -> Narrowed | None: ...

    @abstractmethod
    def stmt(self, s: ast.stmt) -> None: ...

    @abstractmethod
    def variable(self, target: ast.Name) -> tuple[Func, Var | None]: ...

    @abstractmethod
    def stored_value(self, value: ast.expr, expected: Type | None) -> Type: ...

    @abstractmethod
    def exception_test(self, e: ast.Call, tested: ast.Name) -> bool: ...

    @abstractmethod
    def exception_attribute(self, e: ast.Attribute, base: Type) -> Type: ...

    @abstractmethod
    def names_owner(self, e: ast.expr) -> bool: ...

    @abstractmethod
    def exception_object(self, e: ast.Attribute, base: Type) -> bool: ...

    @abstractmethod
    def start_exceptions(self) -> None: ...

    @abstractmethod
    def exception_conversion(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None: ...

    @abstractmethod
    def kept_cause(self, cause: ast.expr) -> None: ...

    @abstractmethod
    def reject_exception_compare(self, e: ast.Compare, t: Type) -> None: ...

    @abstractmethod
    def is_type_call(self, e: ast.expr) -> bool: ...

    @abstractmethod
    def assign(self, target: ast.expr, value: ast.expr, annot: Type | None) -> None: ...

    @abstractmethod
    def bind_local(self, func: Func, target: ast.Name, var: Var | None, t: Type, kind: Kind = Kind.LOCAL) -> None: ...

    @abstractmethod
    def check_writable(self, target: ast.expr) -> None: ...

    @abstractmethod
    def list_item(self, t: ListT, index: ast.expr) -> Type: ...

    @abstractmethod
    def note_change(self, e: ast.expr) -> None: ...

    @abstractmethod
    def resolve(self, node: ast.expr, allow_none: bool = False) -> Type: ...

    @abstractmethod
    def class_instance(self, node: ast.Subscript) -> ClassT | DynT: ...

    @abstractmethod
    def class_type(self, name: str) -> ClassT | DynT: ...

    @abstractmethod
    def declare_class(self, node: ast.ClassDef) -> None: ...

    @abstractmethod
    def aside(self) -> AbstractContextManager[None]: ...

    @abstractmethod
    def call_named(self, e: ast.Call, name: str) -> Type: ...

    @abstractmethod
    def new_object(self, e: ast.Call, name: str) -> Type: ...

    @abstractmethod
    def instance_named(self, name: str, t: Type | None, at: ast.AST) -> str | None: ...

    @abstractmethod
    def held_value(self, e: ast.expr, t: Type, wanted: Type | None = None) -> Type: ...

    @abstractmethod
    def binop_type(self, op: ast.operator, left: Type, right: Type, node: ast.AST) -> Type: ...

    @abstractmethod
    def distinct_of(self, t: Type) -> Distinct | None: ...

    @abstractmethod
    def named_here(self, t: Type) -> Type: ...

    @abstractmethod
    def distinct_attribute(self, e: ast.Attribute, base: Type, kind: Distinct) -> Type | None: ...

    @abstractmethod
    def enum_property(self, e: ast.Attribute, base: EnumT) -> Type | None: ...

    @abstractmethod
    def enum_method(self, e: ast.Call, f: ast.Attribute, recv: EnumT) -> Type | None: ...

    @abstractmethod
    def enum_text(self, a: ast.expr, t: Type) -> ast.Call | None: ...

    @abstractmethod
    def distinct_method(self, e: ast.Call, f: ast.Attribute, recv: Type, kind: Distinct) -> Type: ...

    @abstractmethod
    def distinct_operator(self, e: ast.BinOp, left: Type) -> Type | None: ...

    @abstractmethod
    def distinct_new(self, e: ast.Call, name: str) -> Type: ...

    @abstractmethod
    def distinct_comparison(self, left: Type, right: Type, e: ast.Compare) -> None: ...

    @abstractmethod
    def reject_distinct_repr(self, t: Type, node: ast.expr, code: Code, kind: str) -> None: ...

    @abstractmethod
    def narrowing(self, test: ast.expr) -> tuple[Narrowed, Narrowed]: ...

    @abstractmethod
    def narrowed_block(self, body: list[ast.stmt], names: Narrowed) -> Narrowed | None: ...

    @abstractmethod
    def narrow_stored(self, s: ast.Assign | ast.AnnAssign) -> None: ...

    @abstractmethod
    def kill_assigned(self, body: list[ast.stmt], lent: bool = False) -> None: ...

    @abstractmethod
    def partial_kind(self, e: ast.expr, kind: type[ast.expr]) -> str | None: ...

    @abstractmethod
    def plain_class(self, t: Type, node: ast.expr, kind: str = "repr") -> str | None: ...

    @abstractmethod
    def require_shown(self, t: Type, node: ast.expr, code: Code, kind: str = "str") -> None: ...

    @abstractmethod
    def virtual_call(self, e: ast.Call, f: ast.Attribute, callee: Func, recv: DynT) -> None: ...

    @abstractmethod
    def instance_call(self, e: ast.Call) -> Type: ...

    @abstractmethod
    def callable_call(self, e: ast.Call) -> Type: ...

    @abstractmethod
    def list_literal(self, e: ast.List | ast.Tuple, expected: Type | None) -> Type: ...

    def define_local(self, name: str, t: Type, spelling: str, kind: Kind = Kind.LOCAL) -> None:
        self.current().vars[name] = Var(kind, t, spelling)

    def changed_in_place(self, base: ast.expr, t: Type) -> None:
        self.pinned.add(base)
        self.receive(base, t, Mode.INOUT)

    @abstractmethod
    def entry_type(self, e: ast.Subscript, base: Type) -> Type: ...

    @abstractmethod
    def key_of(self, t: DictT, key: ast.expr) -> None: ...

    @abstractmethod
    def type_name(self, e: ast.Attribute) -> Type: ...

    @abstractmethod
    def record_names(self) -> set[str]: ...

    @abstractmethod
    def written_type(self, text: str, at: ast.expr) -> Type: ...

    @abstractmethod
    def result_of(self, name: str, at: ast.expr) -> Type: ...

    @abstractmethod
    def freeze(self, e: ast.expr) -> None: ...

    @abstractmethod
    def json_objects(self, t: Type) -> bool: ...

    @abstractmethod
    def alone(self, t: Type) -> bool: ...

    @abstractmethod
    def any_conversion(self, e: ast.expr, conversion: str, target: Type) -> Type: ...

    @abstractmethod
    def number_held(self, e: ast.Call, name: str, t: Type) -> Type | None: ...

    @abstractmethod
    def widened(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None: ...

    @abstractmethod
    def any_held(self, e: ast.expr) -> Type | None: ...

    @abstractmethod
    def same_value(self, key: str, value: ast.expr) -> Narrowed: ...

    @abstractmethod
    def opened(self, e: ast.expr) -> bool: ...

    @abstractmethod
    def any_test(self, e: ast.Call, value: ast.expr, tested: list[ast.Name]) -> Type: ...

    @abstractmethod
    def type_test(self, e: ast.Compare) -> Type | None: ...
