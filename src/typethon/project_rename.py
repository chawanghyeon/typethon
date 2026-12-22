import ast
import re
from dataclasses import dataclass, field
from typing import TypeVar

from typethon.astutil import (
    Comprehension,
    ComprehensionScopes,
    assigned_target,
    binder_name,
    comprehension_targets,
    global_names,
    placed,
    string_literal,
)
from typethon.class_shape import constant
from typethon.codes import Code
from typethon.errors import error_at, help_only
from typethon.syntax import calls_type_var, declares_exports, future_fix, import_line

DOTTED = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")
N = TypeVar("N", bound=ast.AST)
SCOPES = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.Lambda,
    ast.ClassDef,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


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
    namespace: dict[str, Binding] = field(default_factory=dict)
    defs: list[str] = field(default_factory=list)
    imported: set[str] = field(default_factory=set)
    exports: list[str] | None = None


@dataclass
class Names:
    units: dict[str, Unit]
    internal: dict[tuple[str, str], str]
    defined: set[str]
    shared: set[str]


@dataclass
class Scope:
    names: set[str]
    of_class: bool = False


def declared(node: ast.AST) -> set[str]:
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
        return {node.id}
    name = binder_name(node)
    return set() if name is None else {name}


def bound_names(body: list[ast.stmt]) -> set[str]:
    names: set[str] = set()
    shared: set[str] = set()
    work: list[ast.AST] = list(body)
    while work:
        node = work.pop()
        names |= declared(node)
        shared |= global_names([node])
        if not isinstance(node, SCOPES):
            work.extend(ast.iter_child_nodes(node))
    return names - shared


def parameters(args: ast.arguments) -> set[str]:
    return {a.arg for a in ast.walk(args) if isinstance(a, ast.arg)}


def dotted(node: ast.Attribute) -> tuple[ast.Name, list[ast.Attribute]] | None:
    attrs: list[ast.Attribute] = []
    inner: ast.expr = node
    while isinstance(inner, ast.Attribute):
        attrs.append(inner)
        inner = inner.value
    return (inner, attrs[::-1]) if isinstance(inner, ast.Name) else None


class Renamer(ComprehensionScopes):
    def __init__(self, unit: Unit, names: Names) -> None:
        super().__init__()
        self.unit = unit
        self.names = names
        self.scopes: list[Scope] = []
        self.annotating = False
        self.postponed = "annotations" in unit.imported

    def reset(self) -> None:
        self.scopes.clear()
        self.annotating = False

    def visible(self, name: str) -> bool:
        crossed = False
        for scope in reversed(self.scopes):
            if scope.of_class and crossed:
                continue
            if name in scope.names:
                return True
            crossed = crossed or not scope.of_class
        return False

    def binding(self, name: str) -> Binding | None:
        return None if self.visible(name) else self.unit.namespace.get(name)

    def top_name(self, name: str) -> str:
        return self.names.internal.get((self.unit.key, name), name)

    def available(self, node: ast.Name, bound: Binding) -> None:
        if not bound.typing_only or (self.annotating and self.postponed):
            return
        message = f"`{node.id}` is imported only under `if TYPE_CHECKING:`, so CPython has no such name when this runs"
        fix = help_only("import it outside `if TYPE_CHECKING:`")
        if self.annotating:
            line = import_line(self.unit.tree)
            fix = future_fix(line)
            message += "; a quoted annotation or `from __future__ import annotations` reads it as a type only"
        raise error_at(node, Code.UNRESOLVED_REFERENCE, message, fix)

    def free(self, node: ast.Name) -> None:
        taken = node.id in self.names.defined and node.id not in self.names.shared
        if taken and not self.visible(node.id):
            raise error_at(
                node,
                Code.NAME_CONFLICT,
                f"`{node.id}` is not defined or imported in this file, but another file defines one, and the"
                " compiler joins the files into one program, where CPython would raise NameError",
                help_only(f"import `{node.id}` from the file that defines it"),
            )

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
        bound = self.binding(node.id)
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
                return made
            attrs[k + 1].value = made
            return node
        node.value = self.visit(node.value)
        return node

    def dotted_text(self, token: str, at: ast.AST) -> str:
        first, *rest = token.split(".")
        bound = self.binding(first)
        if bound is None:
            return token
        if bound.name is not None:
            return ".".join([self.names.internal[bound.definition()], *rest])
        k, found = self.reach(bound, rest, at)
        return ".".join([self.names.internal[found.definition()], *rest[k + 1 :]])

    def visit_Constant(self, node: ast.Constant) -> ast.Constant:
        if self.annotating and isinstance(node.value, str):
            node.value = DOTTED.sub(lambda m: self.dotted_text(m.group(), node), node.value)
        return node

    def annotation(self, e: ast.expr) -> ast.expr:
        saved, self.annotating = self.annotating, True
        try:
            return self.visit(e)
        finally:
            self.annotating = saved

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

    def visit_Assign(self, node: ast.Assign) -> ast.Assign:
        self.generic_visit(node)
        if self.scopes:
            return node
        target = assigned_target(node)
        call = node.value
        if isinstance(call, ast.Call) and calls_type_var(call) and isinstance(target, ast.Name) and call.args:
            if string_literal(call.args[0]) is not None:
                call.args[0] = placed(ast.Constant(target.id), call.args[0])
        if declares_exports(node):
            self.exported(node)
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AnnAssign:
        node.annotation = self.annotation(node.annotation)
        node.target = self.visit(node.target)
        if node.value is not None:
            node.value = self.visit(node.value)
        if not self.scopes and declares_exports(node):
            self.exported(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.Call:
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

    def inside(self, body: list[ast.stmt], scope: Scope) -> list[ast.stmt]:
        self.scopes.append(scope)
        made = self.visited(body)
        self.scopes.pop()
        return made

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.stmt:
        self.heading(node)
        node.args = self.visit(node.args)
        if node.returns is not None:
            node.returns = self.annotation(node.returns)
        node.body = self.inside(node.body, Scope(bound_names(node.body) | parameters(node.args)))
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Global(self, node: ast.Global) -> ast.Global:
        node.names = [self.top_name(name) for name in node.names]
        return node

    def visit_Lambda(self, node: ast.Lambda) -> ast.Lambda:
        node.args = self.visit(node.args)
        self.scopes.append(Scope(parameters(node.args)))
        node.body = self.visit(node.body)
        self.scopes.pop()
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.heading(node)
        node.bases, node.keywords = self.visited(node.bases), self.visited(node.keywords)
        node.body = self.inside(node.body, Scope(bound_names(node.body), True))
        return node

    def enter(self, node: Comprehension) -> None:
        self.scopes.append(Scope(comprehension_targets(node)))

    def leave(self) -> None:
        self.scopes.pop()
