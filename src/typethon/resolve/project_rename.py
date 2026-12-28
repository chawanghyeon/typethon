import ast
import builtins
import re
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import TypeGuard, TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, import_fix
from typethon.syntax.annotation_parts import last_name
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name
from typethon.syntax.declarations import definition_names
from typethon.syntax.expressions import string_literal
from typethon.syntax.imports import Imported, imported_by, imports_in
from typethon.syntax.names import IDENTIFIER
from typethon.syntax.scopes import (
    Bound,
    Comprehension,
    ComprehensionScopes,
    Function,
    bound_within,
    comprehension_targets,
    global_names,
    parameter_names,
    scope_table,
)
from typethon.syntax.statements import assigned_names, assigned_target
from typethon.syntax.walk import children, own_nodes, walk
from typethon.validate.annotation_names import future_fix
from typethon.validate.class_shape import ENUM_BASES, constant, declared_alias, is_type_form
from typethon.validate.exports import declares_exports
from typethon.validate.imports import IMPORTED_NAMES
from typethon.validate.type_names import calls_type_var

DOTTED = re.compile(rf"{IDENTIFIER.pattern}(?:\.{IDENTIFIER.pattern})*")
N = TypeVar("N", bound=ast.AST)
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
WRITTEN_TYPES = (int, float, complex, bool, str, bytes, bytearray, list, dict, set, frozenset, tuple, object, type)
FORMS = {name for name in IMPORTED_NAMES if name.islower()}
HIDING = (Bound.STORED, Bound.DELETED, Bound.CAUGHT, Bound.CAPTURED, Bound.DEFINED)
LOADING = (Bound.STORED, Bound.LEAKED, Bound.CAUGHT, Bound.CAPTURED)


@dataclass(frozen=True)
class Binding:
    module: str
    name: str | None = None
    typing_only: bool = False

    def target(self) -> tuple[str, str | None]:
        return self.module, self.name

    def definition(self) -> tuple[str, str]:
        assert self.name is not None
        return self.module, self.name


@dataclass
class Unit:
    key: str
    package: str
    text: str
    label: str
    file: int
    root: bool = False
    tree: ast.Module = field(default_factory=lambda: ast.Module([], []))
    state: str = "new"
    broken: bool = False
    installed: bool = False
    namespace: dict[str, Binding] = field(default_factory=dict)
    defs: list[str] = field(default_factory=list)
    nodes: dict[str, ast.stmt] = field(default_factory=dict)
    imported: set[str] = field(default_factory=set)
    exports: list[str] | None = None
    for_types: set[ast.stmt] = field(default_factory=set)
    outside: set[str] = field(default_factory=set)
    late: list[ast.Import | ast.ImportFrom] = field(default_factory=list)
    renamed_imports: dict[str, str] = field(default_factory=dict)
    imports: list[tuple[int, str]] = field(default_factory=list)
    late_keys: set[str] = field(default_factory=set)
    rebound: dict[str, str] = field(default_factory=dict)
    taken: list[tuple[ast.stmt, Binding]] = field(default_factory=list)
    passing: set[str] = field(default_factory=set)
    passed: dict[str, Imported] = field(default_factory=dict)
    raised: set[str] = field(default_factory=set)

    @property
    def held(self) -> set[str]:
        return {name for name, bound in self.namespace.items() if not bound.typing_only}


@dataclass
class Names:
    units: dict[str, Unit]
    internal: dict[tuple[str, str], str]
    defined: set[str]
    shared: set[str]
    imported: set[str] = field(default_factory=set)
    taken: set[str] = field(default_factory=set)
    given: dict[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass
class Frame:
    names: set[str]
    of_class: bool = False
    renamed: dict[str, str] = field(default_factory=dict)
    waiting: set[str] = field(default_factory=set)


def replaceable(name: str) -> bool:
    value = getattr(builtins, name, None)
    if name.startswith("_") or value is None or value in WRITTEN_TYPES:
        return False
    return not (isinstance(value, type) and issubclass(value, BaseException))


def names_defined(node: ast.stmt) -> list[str]:
    if isinstance(node, DEFINITIONS):
        return [node.name]
    return assigned_names(node) if isinstance(node, ast.Assign | ast.AnnAssign) else []


def names_of_file(tree: ast.Module) -> set[str]:
    return {i.local for i in imports_in(tree)}.union(*bound_within(tree).values())


def names_bound_otherwise(node: ast.stmt) -> set[str]:
    if names_defined(node):
        return set()
    if isinstance(node, ast.Import | ast.ImportFrom):
        return {i.local for i in imported_by(node)}
    return set[str]().union(*bound_within(node).values())


def names_given(node: ast.stmt) -> set[str]:
    if isinstance(node, ast.AnnAssign) and node.value is None:
        return set()
    return {*names_defined(node), *names_bound_otherwise(node)}


def names_loading(body: list[ast.stmt]) -> set[str]:
    top = ast.Module(body, [])
    added = {n.target for n in own_nodes(top) if isinstance(n, ast.AugAssign)}
    scope = scope_table(top)
    return {name for name in scope.names(*LOADING) if not added.issuperset(scope.sites[name])}


def read_at_once(node: ast.AST) -> Iterator[str]:
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
        yield node.id
    later = node.body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) else []
    held = later if isinstance(later, list) else [later]
    for part in children(node):
        if part not in held:
            yield from read_at_once(part)


def replaced_names(tree: ast.Module) -> list[str]:
    imported = {i.local for i in imports_in(tree)}
    return [*replaced_builtins(tree), *sorted((FORMS & definition_names(tree.body)) - imported)]


def replaced_builtins(tree: ast.Module) -> list[str]:
    found: list[str] = []
    read = set[str]()
    for node in tree.body:
        read.update(read_at_once(node))
        found += [n for n in names_defined(node) if replaceable(n) and n not in read and n not in found]
        read.update(names_defined(node))
    otherwise = set[str]().union(*map(names_bound_otherwise, tree.body))
    return [n for n in found if n not in otherwise]


def unused(wanted: str, taken: set[str]) -> str:
    candidate, k = wanted, 1
    while candidate in taken:
        k += 1
        candidate = f"{wanted}_{k}"
    taken.add(candidate)
    return candidate


def own_name(name: str, taken: set[str]) -> str:
    return unused(f"{name}__own", taken)


def body_names(node: Function | ast.ClassDef) -> set[str]:
    scope = scope_table(node)
    rebound = {n.id for n in scope.rebinds}
    return (scope.names(*HIDING) | rebound) - global_names(scope.outer.values())


def plain_locals(node: Function) -> set[str]:
    scope = scope_table(node)
    otherwise = scope.names(*(kind for kind in Bound if kind is not Bound.STORED)) | set(scope.outer)
    handed = {name for n in walk(node) if isinstance(n, ast.Nonlocal) for name in n.names}
    return scope.names(Bound.STORED) - otherwise - handed


def dotted(node: ast.Attribute) -> tuple[ast.Name, list[ast.Attribute]] | None:
    attrs: list[ast.Attribute] = []
    inner: ast.expr = node
    while isinstance(inner, ast.Attribute):
        attrs.append(inner)
        inner = inner.value
    return (inner, attrs[::-1]) if isinstance(inner, ast.Name) else None


def given_elsewhere(at: ast.AST, name: str, home: Unit) -> CompileError:
    message = f"only a function of `{home.label}` can give `{name}` another value"
    advice = help_only(f"write one there that declares `global {name}`, and call it here")
    return error_at(at, Code.UNSUPPORTED_SYNTAX, message, advice)


class Renamer(ComprehensionScopes):
    def __init__(self, unit: Unit, names: Names) -> None:
        super().__init__()
        self.unit = unit
        self.names = names
        self.moved: dict[str, str] = {}
        self.scopes: list[Frame] = []
        self.annotating = self.quoting = self.for_types = False
        self.postponed = "annotations" in unit.imported

    def reset(self, for_types: bool = False) -> None:
        self.scopes.clear()
        self.for_types = for_types
        self.annotating = self.quoting = False

    def frame(self, name: str, stored: bool = False) -> Frame | None:
        inside = self.scopes[-1:]
        around = [scope for scope in reversed(self.scopes[:-1]) if not scope.of_class]
        held = (s for s in [*inside, *around] if name in s.names and (stored or name not in s.waiting))
        return next(held, None)

    def visible(self, name: str) -> bool:
        return self.frame(name) is not None

    def moved_locals(self, node: Function) -> dict[str, str]:
        clashing = plain_locals(node) & (self.names.imported - self.unit.outside)
        made = {name: own_name(name, self.names.taken) for name in sorted(clashing)}
        self.moved.update({new: name for name, new in made.items()})
        return made

    def binding(self, name: str) -> Binding | None:
        return None if self.visible(name) else self.unit.namespace.get(name)

    def top_name(self, name: str) -> str:
        bound = self.unit.namespace.get(name)
        made = (self.unit.key, name) if bound is None or bound.name is None else bound.definition()
        return self.names.internal.get(made, name)

    def available(self, node: ast.Name, bound: Binding) -> None:
        if not bound.typing_only or self.for_types or (self.annotating and self.postponed):
            return
        message = f"`{node.id}` stands only under `if TYPE_CHECKING:`, so CPython has no such name when this runs"
        fix = help_only("move it out of `if TYPE_CHECKING:`")
        if self.annotating:
            fix = future_fix()
            message += "; a quoted annotation or `from __future__ import annotations` reads it as a type only"
        raise error_at(node, Code.UNRESOLVED_REFERENCE, message, fix)

    @cached_property
    def own(self) -> set[str]:
        return names_of_file(self.unit.tree)

    def is_foreign(self, name: str) -> bool:
        if self.annotating or hasattr(builtins, name) or name in self.unit.outside:
            return False
        return name in self.names.given and name not in self.own

    def free(self, node: ast.Name) -> None:
        if self.visible(node.id):
            return
        taken = node.id in self.names.defined and node.id not in self.names.shared
        if taken or self.is_foreign(node.id):
            does = "defines" if taken else "imports"
            raise error_at(
                node,
                Code.NAME_CONFLICT,
                f"`{node.id}` is not defined or imported in this file, but another file {does} one, and the"
                " compiler joins the files into one program, where CPython would raise NameError",
                self.imports(node.id),
            )

    def imports(self, name: str) -> Fix:
        holders = [(u.key, name) for u in self.names.units.values() if name in u.defs and not u.root]
        given = self.names.given.get(name)
        if given is not None and name not in self.names.defined:
            if given[1:] != (name,):
                return help_only(f"import `{name}` in this file too")
            holders = [(given[0], name)]
        if len(holders) != 1:
            return help_only(f"import `{name}` from the file that defines it")
        return replace(import_fix(*holders[0]), applicability=Applicability.UNSAFE)

    def reach(self, head: Binding, attrs: list[str], at: ast.AST) -> tuple[int, Binding]:
        module = self.names.units[head.module]
        for k, attr in enumerate(attrs):
            bound = module.namespace.get(attr)
            if bound is None:
                raise error_at(at, Code.UNRESOLVED_ATTRIBUTE, f"module `{module.key}` has no attribute `{attr}`")
            if bound.name is not None:
                return k, bound
            module = self.names.units[bound.module]
        raise error_at(at, Code.UNSUPPORTED_SYNTAX, f"`{module.key}` is a module, which cannot be used as a value")

    def visit_Name(self, node: ast.Name) -> ast.Name:
        frame = self.frame(node.id, stored=not isinstance(node.ctx, ast.Load))
        if frame is not None:
            node.id = frame.renamed.get(node.id, node.id)
            return node
        bound = self.unit.namespace.get(node.id)
        if bound is None and node.id in self.unit.renamed_imports:
            node.id = self.unit.renamed_imports[node.id]
            return node
        if bound is None:
            self.free(node)
            return node
        if bound.name is None:
            raise error_at(
                node,
                Code.UNSUPPORTED_SYNTAX,
                f"`{node.id}` is a module, so write `{node.id}.name` to use what it holds",
            )
        self.available(node, bound)
        node.id = self.names.internal[bound.definition()]
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        chain = dotted(node)
        head = None if chain is None else self.binding(chain[0].id)
        if chain is not None and head is not None and head.name is None:
            name, attrs = chain
            self.available(name, head)
            k, bound = self.reach(head, [a.attr for a in attrs], node)
            made = placed(ast.Name(self.names.internal[bound.definition()], attrs[k].ctx), attrs[k])
            if k == len(attrs) - 1:
                if not isinstance(node.ctx, ast.Load) and bound.module != self.unit.key:
                    raise given_elsewhere(node, attrs[k].attr, self.names.units[bound.module])
                return made
            attrs[k + 1].value = made
            return node
        node.value = self.visit(node.value)
        return node

    def dotted_text(self, token: str, at: ast.AST) -> str:
        first, *rest = token.split(".")
        bound = self.binding(first)
        if bound is None:
            apart = {} if self.visible(first) else self.unit.renamed_imports
            return ".".join([apart.get(first, first), *rest])
        if bound.name is not None:
            return ".".join([self.names.internal[bound.definition()], *rest])
        k, found = self.reach(bound, rest, at)
        return ".".join([self.names.internal[found.definition()], *rest[k + 1 :]])

    def visit_Constant(self, node: ast.Constant) -> ast.Constant:
        if self.quoting and isinstance(node.value, str):
            node.value = DOTTED.sub(lambda m: self.dotted_text(m.group(), node), node.value)
        return node

    def annotation(self, e: ast.expr) -> ast.expr:
        saved = self.annotating, self.quoting
        self.annotating = self.quoting = True
        try:
            return self.visit(e)
        finally:
            self.annotating, self.quoting = saved

    def holds_text(self, e: ast.expr) -> bool:
        bound = self.binding(e.id) if isinstance(e, ast.Name) else None
        node = None if bound is None else self.names.units[bound.module].nodes.get(bound.name or "")
        bases = node.bases if isinstance(node, ast.ClassDef) else []
        return last_name(e) == "Literal" or any(last_name(b) in ENUM_BASES for b in bases)

    def visit_Subscript(self, node: ast.Subscript) -> ast.Subscript:
        quoting = self.quoting and not self.holds_text(node.value)
        node.value = self.visit(node.value)
        saved, self.quoting = self.quoting, quoting
        node.slice = self.visit(node.slice)
        self.quoting = saved
        return node

    def visit_arg(self, node: ast.arg) -> ast.arg:
        if node.annotation is not None:
            node.annotation = self.annotation(node.annotation)
        return node

    def exported(self, node: ast.Assign | ast.AnnAssign) -> None:
        found = constant(node)
        value = None if found is None else found[1].value
        if not isinstance(value, ast.List | ast.Tuple):
            return
        for item in value.elts:
            bound = self.unit.namespace.get(string_literal(item) or "")
            if isinstance(item, ast.Constant) and bound is not None and bound.name is not None:
                item.value = self.names.internal[bound.definition()]

    @cached_property
    def classes(self) -> set[str]:
        held = [(name, b.name, self.names.units[b.module].nodes) for name, b in self.unit.namespace.items() if b.name]
        return {name for name, made, nodes in held if isinstance(nodes.get(made), ast.ClassDef)}

    def value_of(self, e: ast.expr, names_type: bool) -> ast.expr:
        saved, self.quoting = self.quoting, names_type
        made = self.visit(e)
        self.quoting = saved
        return made

    def visit_Assign(self, node: ast.Assign) -> ast.Assign:
        node.targets = self.visited(node.targets)
        node.value = self.value_of(node.value, not self.scopes and is_type_form(node.value, self.classes))
        if self.scopes:
            return node
        target = assigned_target(node)
        call = node.value
        if isinstance(call, ast.Call) and isinstance(target, ast.Name) and called_name(call) in ("TypeVar", "NewType"):
            if call.args and string_literal(call.args[0]) is not None:
                call.args[0] = placed(ast.Constant(target.id), call.args[0])
        if declares_exports(node):
            self.exported(node)
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AnnAssign:
        alias = not self.scopes and declared_alias(node) is not None
        node.annotation = self.annotation(node.annotation)
        node.target = self.visit(node.target)
        if node.value is not None:
            node.value = self.value_of(node.value, alias)
        if not self.scopes and declares_exports(node):
            self.exported(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.Call:
        saved, self.quoting = self.quoting, False
        made = self.called(node)
        self.quoting = saved
        return made

    def called(self, node: ast.Call) -> ast.Call:
        if not calls_type_var(node):
            self.generic_visit(node)
            return node
        node.args = self.visited(node.args)
        for keyword in node.keywords:
            keyword.value = self.annotation(keyword.value) if keyword.arg == "bound" else self.visit(keyword.value)
        return node

    def visited(self, nodes: list[N]) -> list[N]:
        return [self.visit(n) for n in nodes]

    def heading(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> None:
        if not self.scopes:
            node.name = self.top_name(node.name)
        node.decorator_list = self.visited(node.decorator_list)

    def inside(self, body: list[ast.stmt], frame: Frame) -> list[ast.stmt]:
        self.scopes.append(frame)
        made = self.visited(body)
        self.scopes.pop()
        return made

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.stmt:
        self.heading(node)
        node.args = self.visit(node.args)
        if node.returns is not None:
            node.returns = self.annotation(node.returns)
        imported = {i.local for n in own_nodes(node) for i in imported_by(n)}
        names = body_names(node) | parameter_names(node.args) | imported
        node.body = self.inside(node.body, Frame(names, renamed=self.moved_locals(node)))
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def is_top(self, name: str | None) -> TypeGuard[str]:
        return name is not None and (self.unit.key, name) in self.names.internal and not self.visible(name)

    def caught(self, node: ast.ExceptHandler | ast.MatchAs | ast.MatchStar) -> ast.AST:
        if self.is_top(node.name):
            node.name = self.top_name(node.name)
        return self.generic_visit(node)

    visit_ExceptHandler = visit_MatchAs = visit_MatchStar = caught

    def visit_MatchMapping(self, node: ast.MatchMapping) -> ast.AST:
        if self.is_top(node.rest):
            node.rest = self.top_name(node.rest)
        return self.generic_visit(node)

    def visit_Global(self, node: ast.Global) -> ast.Global:
        node.names = [self.top_name(name) for name in node.names]
        return node

    def visit_Lambda(self, node: ast.Lambda) -> ast.Lambda:
        node.args = self.visit(node.args)
        self.scopes.append(Frame(parameter_names(node.args)))
        node.body = self.visit(node.body)
        self.scopes.pop()
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.heading(node)
        node.bases, node.keywords = self.visited(node.bases), self.visited(node.keywords)
        names = body_names(node)
        self.scopes.append(Frame(names, True, waiting=set(names)))
        for k, item in enumerate(node.body):
            node.body[k] = self.visit(item)
            self.scopes[-1].waiting -= names_given(item)
        self.scopes.pop()
        return node

    def enter(self, node: Comprehension) -> None:
        self.scopes.append(Frame(comprehension_targets(node)))

    def leave(self) -> None:
        self.scopes.pop()
