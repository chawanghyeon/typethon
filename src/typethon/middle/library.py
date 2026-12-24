import ast
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum
from functools import cached_property
from typing import Any, Protocol

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Fix, error_at
from typethon.middle.natives import Natives
from typethon.middle.program import Bindings, Program
from typethon.middle.types import STR, Mode, NewT, OpaqueT, Prim, Type, show
from typethon.syntax.astutil import placed
from typethon.syntax.walk import Transformer, copied

ErrorNumber = Callable[[str], str]
FunctionRewrite = Callable[[ast.FunctionDef, set[str]], object]
Twins = dict[ast.expr, list[tuple[ast.expr, ...]]]
ConstantValue = int | float | str
Key = tuple[str, str]
Overloads = tuple[tuple[str, Callable[[ast.Call], bool]], ...]
QUALIFIER = "__"
MAKE = "make"
DEFINITIONS_FILE = "definitions.py"


class Site(Protocol):
    arguments: dict[ast.Call, list[ast.expr]]
    bindings: Bindings
    types: dict[ast.expr, Type]

    @property
    def executable(self) -> bool: ...

    def bind(self, e: ast.Call, params: list[tuple[str, ast.expr | None]], what: str) -> None: ...

    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type: ...

    def typed_argument(self, a: ast.expr, t: Type | None, mode: Mode, i: int, what: str) -> Type: ...

    def rounded(self, e: ast.Call, name: str) -> Type: ...

    def args(self, e: ast.Call, expected: list[tuple[Type | None, Mode]], what: str) -> list[Type]: ...

    def arity(self, e: ast.Call, given: list[ast.expr], count: int | tuple[int, ...], what: str) -> None: ...

    def keyword_values(
        self, e: ast.Call, names: list[str], what: str, positional: int | None = None
    ) -> dict[str, ast.expr]: ...

    def lend_receiver(self, e: ast.Call) -> None: ...

    def base_type(self, base: ast.expr) -> Type: ...

    def read_twice(self, e: ast.expr) -> ast.expr: ...

    def local(self, name: str) -> bool: ...

    def template(self, e: ast.Call, c: str) -> None: ...

    def derive(self, e: ast.Call, name: str, *given: int, types: tuple[Type, ...] = ()) -> None: ...

    def intrinsic(self, e: ast.Call, name: str) -> None: ...

    def spawned(self, e: ast.Call, what: str) -> list[Type]: ...

    def waited(self, operand: ast.expr) -> Type: ...

    def call_instead(self, e: ast.Call, name: str, args: list[ast.expr], keywords: list[ast.keyword]) -> Type: ...

    def rewritten_call(self, e: ast.expr, call: ast.Call) -> Type: ...

    def listed_over(self, source: ast.expr, t: Type, name: str) -> ast.ListComp: ...

    def freeze(self, e: ast.expr) -> None: ...

    def written_type(self, text: str, at: ast.expr) -> Type: ...

    def annotation(self, e: ast.expr) -> Type: ...

    def result_of(self, name: str, at: ast.expr) -> Type: ...

    def json_objects(self, t: Type) -> bool: ...

    def alone(self, t: Type) -> bool: ...

    def is_function(self, name: str) -> bool: ...

    def named_class(self, e: ast.expr) -> str | None: ...

    def dataclass_fields(self, name: str) -> Mapping[str, Type] | None: ...

    def is_model(self, name: str) -> bool: ...

    def read_again(self, place: ast.expr) -> ast.expr: ...

    def work_out_once(self, e: ast.Call, place: ast.expr, again: list[ast.expr]) -> None: ...


@dataclass(frozen=True)
class DerivedCall:
    types: Sequence[Type]
    result: Type
    args: Sequence[str]
    line: int
    prog: Program
    given: tuple[int, ...] = ()
    named: tuple[Type, ...] = ()


@dataclass(frozen=True)
class CText:
    call: str
    definitions: tuple[str, ...] = ()
    includes: tuple[str, ...] = ()
    asks: tuple[object, ...] = ()
    helpers: tuple[str, ...] = ()


def one_argument(site: Site, e: ast.Call, result: OpaqueT, made: Mapping[Type, str], taken: str) -> Type:
    name = result.name
    (t,) = site.args(e, [(None, Mode.READ)], f"`{name}`")
    if t not in made:
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`{name}` takes {taken}, got {show(t)}")
    site.template(e, made[t])
    return result


CallCheck = Callable[[Site, ast.Call, Type | None], Type]
Settle = Callable[[ast.Module, bool, frozenset[str]], None]
ANY_METHOD = "*"


@dataclass(frozen=True)
class Derived:
    emit: Callable[[DerivedCall], CText]
    check: CallCheck | None = None
    runs: bool = False


@dataclass(frozen=True)
class Emitted:
    prog: Program
    text: str
    functions: Collection[str]
    asynchronous: bool
    served: bool
    asked: Sequence[object] = ()
    lent: Callable[[str, int], bool] = lambda function, argument: False
    kept: object = None


@dataclass(frozen=True)
class Support:
    parts: Sequence[str] = ()
    unicode: frozenset[str] = frozenset()


class Picked(Enum):
    VALUE = "value"
    TEXT = "text"
    NOTHING = "nothing"


@dataclass(frozen=True)
class Variant:
    name: str
    position: int
    parameter: str
    picked: Picked = Picked.VALUE


@dataclass(frozen=True)
class Lowering:
    functions: Sequence[ast.FunctionDef]
    imported: set[str]
    handles: Mapping[str, str]
    executable: bool
    twins: Twins


@dataclass(frozen=True)
class Refusal:
    reason: str
    advice: str | None = None
    fix: Callable[[ast.Module, ast.ImportFrom], Fix | None] | None = None


@dataclass(frozen=True)
class Handle:
    kind: str
    annotation: str
    read: Callable[[ast.Call, bool], str]


def internal_name(module: str, name: str) -> str:
    return f"_{module.replace('.', '_')}_{name}"


@dataclass(frozen=True)
class Distinct:
    qualified: str
    base: Prim = STR
    properties: frozenset[str] = frozenset()
    operators: Mapping[type[ast.operator], str] = field(default_factory=dict)
    refused: Mapping[str, str] = field(default_factory=dict)
    unequal: str = ""
    unshown: tuple[str, str] | None = None

    @property
    def name(self) -> str:
        return self.qualified.rpartition(".")[2]

    @property
    def newtype(self) -> NewT:
        return NewT(self.base.name, internal_name(self.qualified.rpartition(".")[0], self.name))

    @property
    def hidden(self) -> frozenset[str]:
        return frozenset((MAKE, *self.operators.values()))


class Rewriting(Protocol):
    executable: bool
    functions: dict[str, ast.FunctionDef]
    problems: list[CompileError]

    def visit(self, node: ast.AST) -> Any: ...  # noqa: ANN401

    def visit_given(self, call: ast.Call) -> None: ...

    def target(self, e: ast.expr) -> Key | None: ...

    def internal(self, key: Key, shown: str | None = None) -> str: ...

    def definition(self, node: ast.expr, key: Key) -> ast.expr: ...

    def copy_of(self, key: Key, copy: str) -> str: ...

    def refused(self, node: ast.expr, text: str) -> ast.expr: ...

    def require(self, module: str, wanted_by: str) -> None: ...


@dataclass(frozen=True)
class Template:
    name: str
    needs: tuple[str, ...]
    replaced: frozenset[str]
    write: Callable[[ast.stmt, Mapping[str, str], Mapping[str, str]], list[ast.stmt]]


class Forms:
    def __init__(self, program: Rewriting, tree: ast.Module) -> None:
        self.program = program

    def start(self, tree: ast.Module) -> None:
        return

    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        return None

    def method(self, node: ast.Call, func: ast.Attribute) -> ast.expr | None:
        return None

    def subscript(self, node: ast.Subscript, name: str) -> ast.expr | None:
        return None

    def function(self, node: ast.FunctionDef) -> list[ast.stmt] | None:
        return None

    def before_annotation(self, value: ast.expr | None) -> None:
        return

    def after_annotation(self) -> None:
        return

    def template(self, copies: Collection[str]) -> Template | None:
        return None


def defined_in(module: str) -> Mapping[str, str]:
    return {module: f"{module.replace('.', '_')}/{DEFINITIONS_FILE}"}


def member_call(target: ast.expr, name: str, args: list[ast.expr], node: ast.AST) -> ast.Call:
    func = placed(ast.Attribute(copied(target), name, ast.Load()), node)
    return placed(ast.Call(func, args, []), node)


def visiting(rewriter: Transformer) -> FunctionRewrite:
    return lambda func, shadowed: rewriter.visit(func)


@dataclass(frozen=True)
class Library:
    name: str
    natives: Natives = field(default_factory=dict)
    derived: Mapping[str, Derived] = field(default_factory=dict)
    methods: Mapping[str, CallCheck] = field(default_factory=dict)
    prepare: Mapping[str, Callable[[ast.Call], None]] = field(default_factory=dict)
    functions: Mapping[str, CallCheck] = field(default_factory=dict)
    types: tuple[OpaqueT, ...] = ()
    distinct: tuple[Distinct, ...] = ()
    classes: Mapping[str, Mapping[str, CallCheck]] = field(default_factory=dict)
    names: frozenset[str] = frozenset()
    module: bool = False
    scoped: bool = False
    settle: Settle | None = None
    constants: Mapping[str, ConstantValue] = field(default_factory=dict)
    handles: Mapping[str, Handle] = field(default_factory=dict)
    refused: Mapping[str, Refusal] = field(default_factory=dict)
    task_starts: str = ""
    calls_into: tuple[str, str] | None = None
    lower: Callable[[Lowering], FunctionRewrite] | None = None
    variants: Mapping[str, tuple[Variant, ...]] = field(default_factory=dict)
    support: Callable[[Emitted], Support] | None = None
    entry: Callable[[Program], list[str]] | None = None
    headers: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    runtime: Callable[[ErrorNumber], list[str]] | None = None
    sources: Mapping[str, str] = field(default_factory=dict)
    host: Mapping[str, int | str] = field(default_factory=dict)
    since: Mapping[str, tuple[int, int]] = field(default_factory=dict)
    same_as: Mapping[str, Key] = field(default_factory=dict)
    overloads: Mapping[str, Overloads] = field(default_factory=dict)
    only_as: Mapping[str, str] = field(default_factory=dict)
    forms: Callable[[Rewriting, ast.Module], Forms] | None = None
    contained: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Libraries:
    known: tuple[Library, ...] = ()

    @cached_property
    def sources(self) -> Mapping[str, Library]:
        return {module: library for library in self.known for module in library.sources}

    @cached_property
    def same_as(self) -> Mapping[Key, Key]:
        return {(m, name): key for m, library in self.sources.items() for name, key in library.same_as.items()}

    @cached_property
    def overloaded(self) -> Mapping[str, str]:
        found = [item for library in self.known for item in library.overloads.items()]
        return {variant: name for name, variants in found for variant, _ in variants}

    @cached_property
    def contained(self) -> Mapping[str, str]:
        return {name: held for library in self.known for name, held in library.contained.items()}

    @cached_property
    def natives(self) -> Natives:
        return {name: found for library in self.known for name, found in library.natives.items()}

    @cached_property
    def includes(self) -> Mapping[str, tuple[str, ...]]:
        return {native.c: native.includes for overloads in self.natives.values() for native in overloads}

    @cached_property
    def derived(self) -> Mapping[str, Derived]:
        return {name: found for library in self.known for name, found in library.derived.items()}

    @cached_property
    def methods(self) -> Mapping[str, CallCheck]:
        return {name: found for library in self.known for name, found in library.methods.items()}

    @cached_property
    def prepare(self) -> Mapping[str, Callable[[ast.Call], None]]:
        return {name: found for library in self.known for name, found in library.prepare.items()}

    @cached_property
    def functions(self) -> Mapping[str, CallCheck]:
        return {name: found for library in self.known for name, found in library.functions.items()}

    @cached_property
    def types(self) -> Mapping[str, OpaqueT]:
        return {t.name: t for library in self.known if not library.scoped for t in library.types}

    @cached_property
    def scoped_types(self) -> Mapping[str, OpaqueT]:
        return {t.name: t for library in self.known if library.scoped for t in library.types if t.name in library.names}

    @cached_property
    def origins(self) -> Mapping[str, str]:
        return {t.name: library.name for library in self.known for t in library.types}

    @cached_property
    def classes(self) -> Mapping[str, Mapping[str, CallCheck]]:
        return {name: found for library in self.known for name, found in library.classes.items()}

    @cached_property
    def distinct(self) -> Mapping[str, Distinct]:
        return {kind.newtype.label: kind for library in self.known for kind in library.distinct}

    @cached_property
    def distinct_parts(self) -> frozenset[str]:
        return frozenset(part for kind in self.distinct.values() for part in kind.hidden)

    def distinct_named(self, label: str) -> Distinct | None:
        return self.distinct.get(label.rstrip("_"))

    @cached_property
    def modules(self) -> frozenset[str]:
        return frozenset(library.name for library in self.known if library.names)

    @cached_property
    def imports(self) -> Mapping[str, str]:
        return {name: library.name for library in self.known for name in library.names}

    @cached_property
    def homes(self) -> Mapping[str, str]:
        return {name: library.name for library in self.known if not library.scoped for name in library.names}

    @cached_property
    def scoped(self) -> frozenset[str]:
        return frozenset(name for library in self.known if library.scoped for name in library.names)

    @cached_property
    def qualified(self) -> Mapping[str, str]:
        given = [library for library in self.known if library.scoped and library.module]
        return {f"{library.name}.{name}": name for library in given for name in library.names}

    @cached_property
    def standing(self) -> frozenset[str]:
        return frozenset(library.name for library in self.known if library.module)

    @cached_property
    def whole(self) -> frozenset[str]:
        return frozenset(library.name for library in self.known if library.module and not library.scoped)

    @cached_property
    def reserved(self) -> frozenset[str]:
        return (self.standing - self.whole) | set(self.homes)

    def named(self, name: str, brought: frozenset[str]) -> str:
        known = self.qualified.get(name, name)
        return "" if name in self.scoped - brought else known

    def scoped_type(self, name: str, brought: frozenset[str]) -> OpaqueT | None:
        return self.scoped_types.get(self.named(name, brought))

    @cached_property
    def constants(self) -> Mapping[str, ConstantValue]:
        return {path: found for library in self.known for path, found in library.constants.items()}

    @cached_property
    def handles(self) -> Mapping[str, Handle]:
        return {path: found for library in self.known for path, found in library.handles.items()}

    @cached_property
    def refused(self) -> Mapping[str, Refusal]:
        return {path: found for library in self.known for path, found in library.refused.items()}

    @cached_property
    def variants(self) -> Mapping[str, tuple[Variant, ...]]:
        return {name: found for library in self.known for name, found in library.variants.items()}

    def support(self, emitted: Emitted, kept: Mapping[str, object]) -> Support:
        made = [lib.support(replace(emitted, kept=kept.get(lib.name))) for lib in self.known if lib.support is not None]
        return Support([part for s in made for part in s.parts], frozenset().union(*(s.unicode for s in made)))

    @cached_property
    def task_starts(self) -> tuple[str, ...]:
        return tuple(library.task_starts for library in self.known if library.task_starts)

    def caller_of(self, function: str) -> str | None:
        given = (library.calls_into for library in self.known if library.calls_into is not None)
        return next((name for prefix, name in given if function.startswith(prefix)), None)

    def entry(self, prog: Program) -> list[str] | None:
        return next((lib.entry(prog) for lib in self.known if lib.entry is not None and lib.name in prog.kept), None)

    def rewrites(self, given: Lowering) -> list[FunctionRewrite]:
        return [lib.lower(given) for lib in self.known if lib.lower is not None and lib.name in given.imported]

    def headers(self, text: str) -> list[str]:
        files = [item for library in self.known for item in library.headers.items()]
        return [name for name, marks in files if any(mark in text for mark in marks)]

    def runtime(self, used: Collection[str], number: ErrorNumber) -> list[str]:
        return [
            part
            for library in self.known
            if library.name in used and library.runtime is not None
            for part in library.runtime(number)
        ]
