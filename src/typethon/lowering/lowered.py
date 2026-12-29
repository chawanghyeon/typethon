import ast
from collections.abc import Callable
from dataclasses import dataclass, field

from typethon.diagnostics.errors import CompileError
from typethon.lowering.async_loops import Rebound
from typethon.lowering.closures import Lifted
from typethon.lowering.contexts import Managers
from typethon.lowering.file_lowering import Writers
from typethon.lowering.inherit import Copies
from typethon.lowering.patterns import ClassPatterns, Matched
from typethon.lowering.unpacking import Reads
from typethon.middle.library import FunctionRewrite, Twins
from typethon.middle.program import Keyed, Taken


@dataclass(frozen=True)
class Scope:
    classes: ClassPatterns
    callables: set[str]
    yielding: set[str]
    defined: set[str]
    methods: set[str]
    reads: Reads
    managers: Managers
    sys_imported: bool
    own_writers: Writers | None
    rewrites: list[FunctionRewrite]
    rebound: Rebound


@dataclass(frozen=True)
class Untyped:
    at: ast.expr
    alone: bool


@dataclass
class Lowered:
    text_at: Callable[[ast.AST], str] = lambda node: ""
    record: Callable[[CompileError], None] = field(default=lambda error: None)
    fields: dict[str, list[str]] = field(default_factory=dict)
    untyped: dict[str, dict[str, Untyped]] = field(default_factory=dict)
    assembled: set[ast.Call] = field(default_factory=set)
    chained: dict[str, ast.Assign] = field(default_factory=dict)
    taken: dict[str, Taken] = field(default_factory=dict)
    keyed: dict[ast.Call, Keyed] = field(default_factory=dict)
    unpacked: set[ast.Assign] = field(default_factory=set)
    entered: set[ast.Subscript] = field(default_factory=set)
    copies: Copies = field(default_factory=dict)
    matches: dict[ast.If, Matched] = field(default_factory=dict)
    class_tests: set[ast.Call] = field(default_factory=set)
    lifted: dict[str, Lifted] = field(default_factory=dict)
    templates: dict[str, ast.FunctionDef] = field(default_factory=dict)
    class_templates: dict[str, ast.ClassDef] = field(default_factory=dict)
    lone: set[ast.expr] = field(default_factory=set)
    truncated: set[ast.FormattedValue] = field(default_factory=set)
    scope: Scope | None = None
    scopes: dict[ast.Try, int] = field(default_factory=dict)
    twins: Twins = field(default_factory=dict)
