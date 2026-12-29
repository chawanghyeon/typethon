import ast
import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum, auto
from functools import cached_property
from importlib.resources import files
from typing import Any, Protocol

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, Fix, error_at
from typethon.middle.exceptions import EXCEPTIONS
from typethon.middle.limits import Limit
from typethon.middle.natives import PREFIX, Natives
from typethon.middle.program import Bindings, Program, Unfolded
from typethon.middle.typed_keys import TypedDecl
from typethon.middle.types import (
    JSONV,
    STR,
    ClassRules,
    ClassT,
    Mode,
    NewT,
    OpaqueT,
    Prim,
    PythonTwin,
    TaskT,
    Type,
    UnionT,
    show,
)
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name
from typethon.syntax.imports import Imported, imports_in
from typethon.syntax.walk import Transformer, copied

ErrorNumber = Callable[[str], str]
FunctionRewrite = Callable[[ast.FunctionDef, set[str]], object]
Twins = dict[ast.expr, list[tuple[ast.expr, ...]]]
ConstantValue = int | float | str
Key = tuple[str, str]
Overloads = tuple[tuple[str, Callable[[ast.Call], bool]], ...]
QUALIFIER = "__"
HIDDEN_MARK = "$"
MAPPING, SAME_CLASS, MAYBE = "__mapping", "__same", "__maybe"
SIBLINGS = (MAPPING, SAME_CLASS, MAYBE)
MAKE = "make"
DEFINITIONS_FILE = "definitions.py"
DEFINED = re.compile(r"(?m)^(?:def|class) (\w+)")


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

    def is_place(self, e: ast.expr) -> bool: ...

    def local(self, name: str) -> bool: ...

    def template(self, e: ast.Call, c: str, limits: tuple[Limit | None, ...] = ()) -> None: ...

    def derive(
        self, e: ast.Call, name: str, *given: int, types: tuple[Type, ...] = (), words: tuple[str, ...] = ()
    ) -> None: ...

    def cross(self, t: Type, node: ast.expr) -> None: ...

    def intrinsic(self, e: ast.Call, name: str) -> None: ...

    def spawned(self, e: ast.Call, what: str) -> list[Type]: ...

    def waited(self, operand: ast.expr, what: str) -> Type: ...

    def call_instead(self, e: ast.Call, name: str, args: list[ast.expr], keywords: list[ast.keyword]) -> Type: ...

    def rewritten_call(self, e: ast.expr, call: ast.expr) -> Type: ...

    def held_by_library(self, e: ast.expr) -> ast.expr: ...

    def listed_over(self, source: ast.expr, t: Type, name: str) -> ast.ListComp: ...

    def freeze(self, e: ast.expr) -> None: ...

    def written_type(self, text: str, at: ast.expr) -> Type: ...

    def annotation(self, e: ast.expr) -> Type: ...

    def result_of(self, name: str, at: ast.expr) -> Type: ...

    def json_objects(self, t: Type) -> bool: ...

    def alone(self, t: Type) -> bool: ...

    def is_function(self, name: str) -> bool: ...

    def is_lent_function(self, name: str) -> bool: ...

    def twin_of(self, e: ast.Name) -> PythonTwin | None: ...

    def named_class(self, e: ast.expr) -> str | None: ...

    def names_type(self, e: ast.Name) -> bool: ...

    def names_exception(self, e: ast.Name) -> bool: ...

    def is_dataclass(self, name: str) -> bool: ...

    def dataclass_fields(self, name: str) -> Mapping[str, Type] | None: ...

    def maker(self, name: str) -> str | None: ...

    def read_again(self, place: ast.expr) -> ast.expr: ...

    def reads_of(self, e: ast.expr, times: int) -> list[ast.expr]: ...

    def work_out_once(self, e: ast.Call, place: ast.expr, again: list[ast.expr]) -> None: ...

    def shown_fields(self, name: str) -> tuple[str, ...] | None: ...

    def is_typed_dict(self, name: str) -> bool: ...

    def subclasses(self, name: str) -> tuple[str, ...]: ...

    def for_each_held(self, base: str, e: ast.expr, check: Callable[[str], None]) -> None: ...

    def library_class(self, name: str) -> str: ...

    def enum_mixin(self, name: str) -> str: ...


@dataclass(frozen=True)
class DerivedCall:
    types: Sequence[Type]
    result: Type
    args: Sequence[str]
    line: int | str
    prog: Program
    given: tuple[int, ...] = ()
    named: tuple[Type, ...] = ()
    words: tuple[str, ...] = ()


@dataclass(frozen=True)
class CText:
    call: str
    definitions: tuple[str, ...] = ()
    includes: tuple[str, ...] = ()
    asks: tuple[object, ...] = ()
    helpers: tuple[str, ...] = ()
    limits: tuple[Limit | None, ...] = ()
    late: tuple[str, ...] = ()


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
    leaves: bool = False
    takes: tuple[Type | None, ...] = ()
    gives: Type | None = None
    reaches: tuple[str, ...] = ()


@dataclass(frozen=True)
class Emitted:
    prog: Program
    functions: Collection[str]
    called: Collection[str]
    asked: Sequence[object] = ()
    lent: Callable[[str, int], bool] = lambda function, argument: False
    kept: object = None


@dataclass(frozen=True)
class Header:
    file: str
    needs: tuple[str, ...] = ()
    link: tuple[str, ...] = ()
    before: Callable[[ErrorNumber], Sequence[str]] = lambda number: ()
    unicode: frozenset[str] = frozenset()
    late: bool = False
    on_loop: bool = False


Part = str | Header


@dataclass(frozen=True)
class Support:
    parts: Sequence[Part] = ()
    unicode: frozenset[str] = frozenset()
    headers: tuple[Header, ...] = ()


class Picked(Enum):
    VALUE = "value"
    TEXT = "text"
    NOTHING = "nothing"
    TYPE = "type"
    GIVEN = "given"


@dataclass(frozen=True)
class Variant:
    name: str
    position: int
    parameter: str
    picked: Picked = Picked.VALUE
    takes: tuple[Type, ...] = ()


@dataclass(frozen=True)
class Lowering:
    functions: Sequence[ast.FunctionDef]
    imported: set[str]
    executable: bool
    twins: Twins


@dataclass(frozen=True)
class Refusal:
    reason: str
    advice: str | None = None
    fix: Callable[[ast.Module, ast.ImportFrom], Fix | None] | None = None


@dataclass(frozen=True)
class Errors:
    bases: Mapping[str, tuple[str, ...]]
    after: str = ""
    attributes: Mapping[str, str] = field(default_factory=dict)
    homes: Mapping[str, str] = field(default_factory=dict)
    read_like: Mapping[str, str] = field(default_factory=dict)


def internal_name(module: str, name: str) -> str:
    return f"_{module.replace('.', '_')}_{name}"


def sibling_name(name: str, suffix: str) -> str:
    owner, dot, method = name.rpartition(".")
    return f"{owner}{dot}{HIDDEN_MARK if owner else ''}{method}{suffix}"


def sibling_of(name: str) -> tuple[str, str]:
    suffix = next((s for s in SIBLINGS if name.endswith(s)), "")
    return (name.removeprefix(HIDDEN_MARK).removesuffix(suffix), suffix) if suffix else (name, "")


@dataclass(frozen=True)
class Distinct:
    qualified: str
    base: Prim = STR
    properties: frozenset[str] = frozenset()
    operators: Mapping[type[ast.operator], str] = field(default_factory=dict)
    refused: Mapping[str, str] = field(default_factory=dict)
    unequal: str = ""
    twin: PythonTwin | None = None
    above: tuple[str, ...] = ()

    @property
    def name(self) -> str:
        return self.qualified.rpartition(".")[2]

    @property
    def newtype(self) -> NewT:
        return NewT(self.base.name, internal_name(self.qualified.rpartition(".")[0], self.name), self.twin)

    @property
    def hidden(self) -> frozenset[str]:
        return frozenset((MAKE, *self.operators.values()))

    @property
    def either(self) -> "Distinct":
        return Distinct(f"{self.base.name} | {self.name}", self.base, unequal=self.unequal)


class Rewriting(Protocol):
    executable: bool
    functions: dict[str, ast.FunctionDef]
    problems: list[CompileError]

    def visit(self, node: ast.AST) -> Any: ...  # noqa: ANN401

    def visit_given(self, call: ast.Call) -> None: ...

    def target(self, e: ast.expr) -> Key | None: ...

    def makes_generator(self, key: Key) -> bool: ...

    def internal(self, key: Key, shown: str | None = None) -> str: ...

    def definition(self, node: ast.expr, key: Key) -> ast.expr: ...

    def copy_of(self, key: Key, copy: str, shown: str) -> str: ...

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


def written_names(*folders: str) -> list[str]:
    folder = files("typethon").joinpath("libraries")
    return [name for path in folders for name in DEFINED.findall(folder.joinpath(path, DEFINITIONS_FILE).read_text())]


def shared_from(*modules: str) -> dict[str, Key]:
    return {name: (module, name) for module in modules for name in written_names(module)}


def members_of(paths: Iterable[str]) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for path in paths:
        module, _, name = path.partition("/")[0].rpartition(".")
        found.setdefault(module, set()).update(() if name.startswith("$") else (name,))
    return found


def member_call(target: ast.expr, name: str, args: list[ast.expr], node: ast.AST) -> ast.Call:
    func = placed(ast.Attribute(copied(target), name, ast.Load()), node)
    return placed(ast.Call(func, args, []), node)


def visiting(rewriter: Transformer) -> FunctionRewrite:
    return lambda func, shadowed: rewriter.visit(func)


class Phase(Enum):
    WRITTEN = auto()
    NAMED = auto()
    DECORATED = auto()
    INCLUDED = auto()
    FLAGS = auto()
    ENUMS = auto()
    TYPED_DICTS = auto()
    PROGRAMS = auto()
    MODELS = auto()


@dataclass
class Expansion:
    errors: Diagnostics
    libraries: "Libraries"
    executable: bool = True
    runs: bool = True
    renames: dict[str, str] = field(default_factory=dict)
    kept: dict[str, object] = field(default_factory=dict)
    needs: set[str] = field(default_factory=set)
    typed_dicts: dict[str, TypedDecl] = field(default_factory=dict)
    makers: dict[str, str] = field(default_factory=dict)
    called: set[str] = field(default_factory=set)
    held_by_python: dict[str, ast.stmt] = field(default_factory=dict)

    def program_only(
        self, tree: ast.Module, module: str, outside: tuple[str, str], served: tuple[str, str] | None = None
    ) -> bool:
        problem = served if self.executable else outside
        if problem is None or (self.executable and not self.libraries.serves(tree)):
            return True
        for stmt in tree.body:
            if isinstance(stmt, ast.Import) and any(a.name == module for a in stmt.names):
                self.errors.unsupported(stmt, *problem)
        return False


@dataclass(frozen=True)
class Stage:
    phase: Phase
    run: Callable[[ast.Module, Expansion], object]


@dataclass(frozen=True)
class Otherwise:
    takes: tuple[str, ...]
    wants: str
    advice: str


@dataclass(frozen=True)
class LiteralCalls:
    picks: Callable[[ast.expr], bool]
    displays: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Known:
    held: Callable[[str], ast.expr | None]
    types: Mapping[ast.expr, Type]


@dataclass(frozen=True)
class Told:
    text: str
    type: Type | None
    allows: Callable[[Type], bool]
    converts: Callable[[Type], bool]


@dataclass(frozen=True)
class Packages:
    loads: Callable[[Imported], ast.expr]
    tells: Callable[[ast.expr, Known], Told | None]


@dataclass(frozen=True)
class Library:
    name: str
    natives: Natives = field(default_factory=dict)
    derived: Mapping[str, Derived] = field(default_factory=dict)
    methods: Mapping[str, CallCheck] = field(default_factory=dict)
    unplaced: Mapping[str, Type] = field(default_factory=dict)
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
    facts: Mapping[str, object] = field(default_factory=dict)
    refused: Mapping[str, Refusal] = field(default_factory=dict)
    task_starts: str = ""
    calls_into: tuple[tuple[str, ...], str] | None = None
    lower: Callable[[Lowering], FunctionRewrite] | None = None
    variants: Mapping[str, tuple[Variant, ...]] = field(default_factory=dict)
    otherwise: Mapping[str, Otherwise] = field(default_factory=dict)
    whole: Mapping[str, str] = field(default_factory=dict)
    gathers: tuple[str, ...] = ()
    made_by: Mapping[str, Mapping[str, tuple[str, ...]]] = field(default_factory=dict)
    copied: tuple[str, ...] = ()
    support: Callable[[Emitted], Support] | None = None
    entry: Callable[[Program], list[str]] | None = None
    headers: tuple[Header, ...] = ()
    type_headers: Mapping[Type, tuple[str, ...]] = field(default_factory=dict)
    sources: Mapping[str, str] = field(default_factory=dict)
    host: Mapping[str, int | str] = field(default_factory=dict)
    since: Mapping[str, tuple[int, int]] = field(default_factory=dict)
    same_as: Mapping[str, Key] = field(default_factory=dict)
    overloads: Mapping[str, Overloads] = field(default_factory=dict)
    only_as: Mapping[str, str] = field(default_factory=dict)
    forms: Callable[[Rewriting, ast.Module], Forms] | None = None
    contained: Mapping[str, str] = field(default_factory=dict)
    walked_by: Mapping[str, str] = field(default_factory=dict)
    imported_from: Mapping[str, str] = field(default_factory=dict)
    typing_names: Mapping[str, str] = field(default_factory=dict)
    class_rules: Mapping[str, ClassRules] = field(default_factory=dict)
    hidden: Mapping[str, Prim] = field(default_factory=dict)
    unchanging: tuple[str, ...] = ()
    marks: tuple[Type, ...] = ()
    errors: Errors | None = None
    main_calls: Mapping[str, str] = field(default_factory=dict)
    runs_first: tuple[str, ...] = ()
    runs_last: tuple[str, ...] = ()
    rewritten: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    packages: tuple[str, ...] = ()
    wrapper_mark: Key | None = None
    folder_class: str = ""
    versioned: bool = False
    generics: Mapping[str, Callable[[Type], Type]] = field(default_factory=dict)
    runner: str = ""
    fills: Mapping[str, str] = field(default_factory=dict)
    stages: tuple[Stage, ...] = ()
    finish: Callable[[Program, Expansion], None] | None = None
    unfolds: Callable[[ast.Module, dict[str, str]], Unfolded] | None = None
    serves: Callable[[ast.Module], bool] | None = None
    commands: Callable[[ast.Module], bool] | None = None
    literal_calls: Callable[[ast.Module], LiteralCalls] | None = None
    extends: Mapping[str, object] = field(default_factory=dict)
    installed: Packages | None = None
    pure: tuple[str, ...] = ()
    outside: tuple[str, ...] = ()
    writes_json: tuple[str, ...] = ()
    whole_names: tuple[str, ...] = ()
    writes: tuple[str, ...] = ()
    offers: tuple[str, ...] = ()

    def supported(self, emitted: Emitted) -> Support:
        kept = emitted.prog.kept.get(self.name)
        return Support() if self.support is None else self.support(replace(emitted, kept=kept))


@dataclass(frozen=True)
class Libraries:
    known: tuple[Library, ...] = ()

    @cached_property
    def sources(self) -> Mapping[str, Library]:
        return {module: library for library in self.known for module in library.sources}

    @cached_property
    def whole_names(self) -> frozenset[str]:
        return frozenset(name for library in self.known for name in library.whole_names)

    @cached_property
    def written(self) -> frozenset[str]:
        return frozenset(name for library in self.known for name in library.writes)

    @cached_property
    def families(self) -> tuple[str, ...]:
        return tuple(name[:-1] for name in self.written if name.endswith("*"))

    def writes(self, name: str) -> bool:
        return name in self.written or name.startswith(self.families)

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
    def imported_from(self) -> Mapping[tuple[str, str], str]:
        return {(x.name, name): home for x in self.known for name, home in x.imported_from.items()}

    @cached_property
    def typing_names(self) -> Mapping[str, tuple[str, str]]:
        return {old: (x.name, name) for x in self.known for old, name in x.typing_names.items()}

    @cached_property
    def walked_by(self) -> Mapping[str, str]:
        return {name: walker for library in self.known for name, walker in library.walked_by.items()}

    @cached_property
    def class_rules(self) -> Mapping[str, ClassRules]:
        return {name: rules for library in self.known for name, rules in library.class_rules.items()}

    def object_type(self, name: str) -> ClassT:
        return JSONV if name == JSONV.name else ClassT(name, self.class_rules.get(name.partition("[")[0], ClassRules()))

    @cached_property
    def hidden(self) -> Mapping[str, Prim]:
        return {name: t for library in self.known for name, t in library.hidden.items()}

    @cached_property
    def unchanging(self) -> frozenset[str]:
        return frozenset(name for library in self.known for name in library.unchanging)

    @cached_property
    def marks(self) -> frozenset[Type]:
        return frozenset(mark for library in self.known for mark in library.marks)

    def asked(self, t: Type) -> Type:
        held = [m for m in t.members if m not in self.marks] if isinstance(t, UnionT) else []
        return held[0] if len(held) == 1 else t

    @cached_property
    def exceptions(self) -> Mapping[str, tuple[str, ...]]:
        given = [library.errors for library in self.known if library.errors is not None]
        behind = {name: [e.bases for e in given if e.after == name] for name in EXCEPTIONS}
        table = [part for name, bases in EXCEPTIONS.items() for part in ({name: bases}, *behind[name])]
        return {name: bases for part in table for name, bases in part.items()}

    @cached_property
    def error_homes(self) -> Mapping[str, str]:
        given = [library.errors for library in self.known if library.errors is not None]
        return {name: module for e in given for name, module in e.homes.items()}

    @cached_property
    def error_attributes(self) -> Mapping[tuple[str, str], str]:
        given = [library.errors for library in self.known if library.errors is not None]
        read = {(name, key): reader for e in given for name in e.bases for key, reader in e.attributes.items()}
        alike = [(name, other) for e in given for name, other in e.read_like.items()]
        return read | {(name, key): reader for name, like in alike for (of, key), reader in read.items() if of == like}

    @cached_property
    def headers(self) -> Mapping[str, Header]:
        return {header.file: header for library in self.known for header in library.headers}

    @cached_property
    def type_headers(self) -> Mapping[Type, tuple[str, ...]]:
        return {t: files for library in self.known for t, files in library.type_headers.items()}

    def runs_on_loop(self, t: Type) -> bool:
        return isinstance(t, TaskT) or any(self.headers[file].on_loop for file in self.type_headers.get(t, ()))

    def with_needs(self, files: Iterable[str]) -> set[str]:
        found, pending = set[str](), list(files)
        while pending:
            file = pending.pop()
            if file not in found:
                found.add(file)
                pending += self.headers[file].needs
        return found

    def listed(self, part: Part) -> Part:
        return self.headers[part.file] if isinstance(part, Header) else part

    @cached_property
    def main_calls(self) -> Mapping[str, str]:
        return {name: call for library in self.known for name, call in library.main_calls.items()}

    @cached_property
    def runs_first(self) -> tuple[str, ...]:
        return tuple(name for library in self.known for name in library.runs_first)

    @cached_property
    def runs_last(self) -> tuple[str, ...]:
        return tuple(name for library in self.known for name in library.runs_last)

    @cached_property
    def rewritten(self) -> Mapping[str, tuple[str, ...]]:
        return {module: names for library in self.known for module, names in library.rewritten.items()}

    def loaded_package(self, i: Imported) -> ast.expr:
        return self.outside_packages.loads(i)

    def told(self, e: ast.expr, known: Known) -> Told | None:
        return self.outside_packages.tells(e, known)

    @cached_property
    def outside_packages(self) -> Packages:
        return next(library.installed for library in self.known if library.installed is not None)

    def type_outside(self, value: ast.AST | None) -> OpaqueT | None:
        opened = [t for library in self.known for t in library.types if isinstance(t, OpaqueT) and t.rules.open]
        name = called_name(value) if isinstance(value, ast.Call) else None
        return next((t for t in opened if name is not None and name.startswith(f"{PREFIX}{t.rules.open}_")), None)

    def leads_outside(self, value: ast.AST | None) -> bool:
        return self.type_outside(value) is not None

    @cached_property
    def packages(self) -> frozenset[str]:
        return frozenset((*self.rewritten, *(name for library in self.known for name in library.packages)))

    @cached_property
    def versioned(self) -> str:
        return next((library.name for library in self.known if library.versioned), "")

    @cached_property
    def folder_class(self) -> Key:
        return next((library.name, library.folder_class) for library in self.known if library.folder_class)

    @cached_property
    def wrapper_marks(self) -> Mapping[str, str]:
        marks = (library.wrapper_mark for library in self.known if library.wrapper_mark is not None)
        return {name: module for module, name in marks}

    @cached_property
    def generics(self) -> Mapping[str, Callable[[Type], Type]]:
        return {path: made for library in self.known for path, made in library.generics.items()}

    @cached_property
    def runner(self) -> str:
        return next((library.runner for library in self.known if library.runner), "")

    @cached_property
    def fills(self) -> Mapping[str, str]:
        return {prefix: shown for library in self.known for prefix, shown in library.fills.items()}

    def named_method(self, name: str, written: str) -> str:
        given = ((shown, name.removeprefix(prefix)) for prefix, shown in self.fills.items() if name.startswith(prefix))
        return next((shown.format(rest) for shown, rest in given), f"`{written}`")

    @cached_property
    def natives(self) -> Natives:
        return {name: found for library in self.known for name, found in library.natives.items()}

    @cached_property
    def includes(self) -> Mapping[str, tuple[str, ...]]:
        return {native.c: native.includes for overloads in self.natives.values() for native in overloads}

    @cached_property
    def limits(self) -> Mapping[str, tuple[Limit | None, ...]]:
        return {native.c: native.limits for overloads in self.natives.values() for native in overloads}

    @cached_property
    def leaving(self) -> set[str]:
        return {name for name, found in self.derived.items() if found.leaves}

    @cached_property
    def derived(self) -> Mapping[str, Derived]:
        return {name: found for library in self.known for name, found in library.derived.items()}

    @cached_property
    def methods(self) -> Mapping[str, CallCheck]:
        return {name: found for library in self.known for name, found in library.methods.items()}

    @cached_property
    def unplaced(self) -> Mapping[str, Type]:
        return {name: t for library in self.known for name, t in library.unplaced.items()}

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

    def gives_function(self, path: str, brought: frozenset[str]) -> bool:
        name = self.named(path, brought)
        return name in self.functions or name in self.derived or self.distinct_named(name) is not None

    def scoped_type(self, name: str, brought: frozenset[str]) -> OpaqueT | None:
        return self.scoped_types.get(self.named(name, brought))

    @cached_property
    def constants(self) -> Mapping[str, ConstantValue]:
        return {path: found for library in self.known for path, found in library.constants.items()}

    @cached_property
    def facts(self) -> Mapping[str, object]:
        return {path: found for library in self.known for path, found in {**library.constants, **library.facts}.items()}

    @cached_property
    def refused(self) -> Mapping[str, Refusal]:
        return {path: found for library in self.known for path, found in library.refused.items()}

    @cached_property
    def provided(self) -> Mapping[str, frozenset[str]]:
        given = members_of((*self.functions, *self.derived, *self.constants))
        found = {module: names for module, names in given.items() if module.partition(".")[0] in self.whole}
        return {module: frozenset(names).union(self.rewritten.get(module, ())) for module, names in found.items()}

    @cached_property
    def written_out(self) -> Mapping[str, frozenset[str]]:
        refused = members_of(self.refused)
        return {module: names.union(refused.get(module, ())) for module, names in self.provided.items()}

    @cached_property
    def writes_json(self) -> frozenset[str]:
        return frozenset(name for library in self.known for name in library.writes_json)

    @cached_property
    def pure(self) -> frozenset[str]:
        return frozenset(call for library in self.known for call in library.pure)

    @cached_property
    def outside(self) -> frozenset[str]:
        return frozenset(read for library in self.known for read in library.outside)

    @cached_property
    def variants(self) -> Mapping[str, tuple[Variant, ...]]:
        return {name: found for library in self.known for name, found in library.variants.items()}

    @cached_property
    def copied(self) -> tuple[str, ...]:
        return tuple(name for library in self.known for name in library.copied)

    def variants_of(self, name: str) -> list[tuple[str, Variant]]:
        owner, _, method = name.rpartition(".")
        template = owner.partition("[")[0]
        first = next((made for made in self.copied if template.startswith(f"{made}_")), template)
        found = self.variants.get(f"{first}.{method}" if owner else name) or self.shaped(name)
        return [(f"{owner}.{v.name.rpartition('.')[2]}" if owner else v.name, v) for v in found]

    def shaped(self, name: str) -> list[Variant]:
        shapes = [(*key.split("*"), found) for key, found in self.variants.items() if "*" in key]
        fits = [(a, b, found) for a, b, found in shapes if name.startswith(a) and name.endswith(b)]
        stems = [(name[len(a) : len(name) - len(b)], v) for a, b, found in fits for v in found]
        return [replace(v, name=v.name.replace("*", stem)) for stem, v in stems]

    def whole_of(self, name: str) -> str | None:
        return next((library.whole[name] for library in self.known if name in library.whole), None)

    def gathers(self, name: str) -> bool:
        return any(name in library.gathers for library in self.known)

    def otherwise_of(self, name: str) -> Otherwise | None:
        return next((library.otherwise[name] for library in self.known if name in library.otherwise), None)

    def makers_of(self, name: str) -> Mapping[str, tuple[str, ...]]:
        return next((library.made_by[name] for library in self.known if name in library.made_by), {})

    def chosen_by_type(self, name: str) -> list[str]:
        made = [maker for makers in self.makers_of(name).values() for maker in makers]
        return [*(other for other, _ in self.variants_of(name)), *self.variant_names.get(name, ()), *made]

    @cached_property
    def variant_names(self) -> Mapping[str, tuple[str, ...]]:
        found = {name: tuple(v.name for v in variants) for name, variants in self.variants.items()}
        listed = {name: (f"{name}.{rules.listed}",) for name, rules in self.class_rules.items() if rules.listed}
        return {**found, **{name: (walker,) for name, walker in self.walked_by.items()}, **listed}

    def variant_parts(self, parts: Collection[str]) -> set[str]:
        found = ((name.rpartition(QUALIFIER)[2], others) for name, others in self.variant_names.items())
        return {other.rpartition(QUALIFIER)[2] for part, others in found if part in parts for other in others}

    def support(self, emitted: Emitted, needed: Iterable[str]) -> Support:
        made = [(library, library.supported(emitted)) for library in self.known]
        placed = [part.file for _, given in made for part in given.parts if isinstance(part, Header)]
        files = self.with_needs([*needed, *(need for file in placed for need in self.headers[file].needs)])
        wanted = [(given.parts, [h for h in library.headers if h.file in files]) for library, given in made]
        parts = [self.listed(part) for given, headers in wanted for part in (*given, *(h for h in headers if h.late))]
        early = tuple(h for _, headers in wanted for h in headers if not h.late)
        return Support(parts, frozenset().union(*(given.unicode for _, given in made)), early)

    @cached_property
    def task_starts(self) -> tuple[str, ...]:
        return tuple(library.task_starts for library in self.known if library.task_starts)

    def caller_of(self, *names: str) -> str | None:
        given = (library.calls_into for library in self.known if library.calls_into is not None)
        return next((caller for starts, caller in given if any(name.startswith(starts) for name in names)), None)

    def run(self, phase: Phase, tree: ast.Module, expansion: Expansion) -> None:
        for library in reversed(self.known):
            for stage in library.stages:
                if stage.phase is phase:
                    stage.run(tree, expansion)

    def finish(self, prog: Program, expansion: Expansion) -> None:
        for library in self.known:
            if library.finish is not None:
                library.finish(prog, expansion)

    def unfold(self, tree: ast.Module, renames: dict[str, str]) -> Unfolded:
        found = Unfolded()
        for library in self.known:
            if library.unfolds is not None:
                found |= library.unfolds(tree, renames)
        return found

    def serves(self, tree: ast.Module) -> bool:
        return any(library.serves(tree) for library in self.known if library.serves is not None)

    def commands(self, tree: ast.Module) -> bool:
        return any(library.commands(tree) for library in self.known if library.commands is not None)

    def imported(self, tree: ast.Module) -> bool:
        return self.serves(tree) and not self.commands(tree)

    def literal_calls(self, tree: ast.Module) -> LiteralCalls | None:
        roots = {found.module.partition(".")[0] for found in imports_in(tree) if found.absolute}
        given = [(library.name, library.literal_calls) for library in self.known if library.literal_calls is not None]
        if roots.isdisjoint(name for name, _ in given):
            return None
        found = [calls(tree) for _, calls in given]
        displays = frozenset(name for calls in found for name in calls.displays)
        return LiteralCalls(lambda func: any(calls.picks(func) for calls in found), displays)

    def extensions(self, name: str) -> tuple[object, ...]:
        return tuple(library.extends[name] for library in self.known if name in library.extends)

    def starter(self, kept: Collection[str]) -> Callable[[Program], list[str]] | None:
        return next((lib.entry for lib in self.known if lib.entry is not None and lib.name in kept), None)

    def entry(self, prog: Program) -> list[str] | None:
        start = self.starter(prog.kept)
        return None if start is None else start(prog)

    def rewrites(self, given: Lowering) -> list[FunctionRewrite]:
        return [lib.lower(given) for lib in self.known if lib.lower is not None and lib.name in given.imported]
