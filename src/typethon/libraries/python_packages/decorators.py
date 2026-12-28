import ast
from collections.abc import Container
from dataclasses import dataclass, field
from functools import cached_property

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.libraries.python_packages.forms import loads_package, opened_by, step
from typethon.libraries.python_packages.marked_defaults import marked_defaults
from typethon.middle.function_names import given_name
from typethon.middle.library import Expansion
from typethon.syntax.annotation_parts import metadata_in
from typethon.syntax.astutil import placed
from typethon.syntax.declarations import defines, functions_by_name
from typethon.syntax.names import read_names
from typethon.syntax.new_nodes import assigning, constants_at, loaded
from typethon.syntax.statements import (
    assigned_name,
    assigned_value,
    assignments,
    called_statement,
    is_docstring,
    lend,
    lent,
)
from typethon.syntax.walk import copied, walk
from typethon.validate.exports import declares_exports, names_in
from typethon.validate.module_values import Receivers, names_defined_later

Function = ast.FunctionDef | ast.AsyncFunctionDef
PLACE = "a decorator of a Python package is taken by a function at the top level of a module"
MOVE = "write the function at the top level of the module, or do this in a Python file"
OUTSIDE = "write the decorator of the package above the others, as the last one to run"


def root_name(e: ast.expr) -> str | None:
    while isinstance(e, ast.Call | ast.Attribute | ast.Subscript):
        e = e.func if isinstance(e, ast.Call) else e.value
    return e.id if isinstance(e, ast.Name) else None


def bound_again(tree: ast.Module) -> set[str]:
    stored = [n.id for s in tree.body for n in walk(s) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]
    named = {name for n in walk(tree) if isinstance(n, ast.Global) for name in n.names}
    return named | {name for name in stored if stored.count(name) > 1}


def before_body(s: ast.stmt) -> list[ast.expr]:
    given = [d for d in (*s.args.defaults, *s.args.kw_defaults) if d is not None] if isinstance(s, Function) else []
    return [*given, *(s.decorator_list if defines(s) else [])]


def notes_of(node: Function) -> list[ast.expr | None]:
    return [*(a.annotation for a in walk(node.args) if isinstance(a, ast.arg)), node.returns]


def in_signatures(tree: ast.Module) -> set[str]:
    written = [note for n in walk(tree) if isinstance(n, Function) for note in notes_of(n)]
    named = [assigned_value(s) for s in tree.body]
    return {name for e in (*written, *named) if e is not None for part in metadata_in(e) for name in read_names(part)}


def given_names(call: ast.Call) -> set[str]:
    parts = [call.func, *call.args, *(k.value for k in call.keywords)]
    return {name for part in parts if (name := root_name(part)) is not None}


@dataclass
class Decorated:
    tree: ast.Module
    given: Expansion
    names: set[str]
    kept: set[str] = field(default_factory=set)
    listed: dict[object, list[str]] = field(default_factory=dict)

    @cached_property
    def values(self) -> dict[str, ast.expr | None]:
        return {name: assigned_value(s) for name, s in assignments(self.tree.body).items()}

    def opened(self, e: ast.expr) -> bool:
        return opened_by(e, self.names)

    def makes(self, s: ast.stmt, wanted: Container[str]) -> str | None:
        name, value = assigned_name(s), assigned_value(s)
        if name is None or name not in wanted or (isinstance(s, ast.AnnAssign) and not self.opened(s.annotation)):
            return None
        made = isinstance(value, ast.Call) and self.opened(value) and not loads_package(value)
        return name if made else None

    def find_kept(self) -> None:
        again, size = bound_again(self.tree), -1
        wanted = in_signatures(self.tree).union(*(read_names(e) for s in self.tree.body for e in before_body(s)))
        calls = [given_names(call) for s in self.tree.body if (call := called_statement(s)) is not None]
        while size != len(wanted):
            size = len(wanted)
            wanted |= {name for names in calls if names & wanted for name in names}
            wanted |= {name for s in self.tree.body if self.makes(s, wanted) for name in read_names(s)}
        for s in self.tree.body:
            if (name := self.makes(s, wanted - again)) is not None:
                self.kept.add(name)
                self.names.add(name)
            elif isinstance(s, Function) and any(map(self.opened, s.decorator_list)):
                self.names.add(s.name)

    def problem(self, node: Function | ast.ClassDef, top: bool) -> CompileError | None:
        opened = [self.opened(d) for d in node.decorator_list]
        if not any(opened):
            return None
        at = node.decorator_list[opened.index(True)]
        if not top or isinstance(node, ast.ClassDef):
            return error_at(at, Code.PACKAGE_OBJECT, PLACE, help_only(MOVE))
        if opened != sorted(opened, reverse=True):
            message = "a decorator of this program cannot take what a decorator of a Python package gives"
            return error_at(node.decorator_list[0], Code.PACKAGE_OBJECT, message, help_only(OUTSIDE))
        return None

    def held(self, name: str, value: ast.expr, at: ast.AST) -> list[ast.stmt]:
        made = assigning(name, step("held", [value], at), at)
        if name.startswith("_") or self.written(name) not in self.listed.get(
            vars(at).get("file"), [self.written(name)]
        ):
            return [made]
        self.given.held_by_python[name] = made
        words = constants_at([self.written(name)], at)
        return [made, placed(ast.Expr(step("shown", [*words, loaded(name, at)], at)), at)]

    def written(self, name: str) -> str:
        return self.given.renames.get(name, name)

    def decorated(self, node: Function) -> list[ast.stmt]:
        made: ast.expr = loaded(hidden := given_name(node.name), node)
        ours = [d for d in node.decorator_list if not self.opened(d)]
        for d in reversed(node.decorator_list[: len(node.decorator_list) - len(ours)]):
            made = placed(ast.Call(d, [made], []), d)
        inner = copied(node)
        inner.name, inner.decorator_list = hidden, ours
        self.given.errors.shown[hidden] = node.name
        statements = self.held(node.name, made, node)
        lend(statements[0], hidden)
        return [inner, *statements]

    def rewritten(self, s: ast.stmt) -> list[ast.stmt]:
        value = assigned_value(s)
        if (name := self.makes(s, self.kept)) is not None and value is not None:
            return self.held(name, value, s)
        if isinstance(s, Function) and any(map(self.opened, s.decorator_list)):
            return self.decorated(s)
        return [s]

    def refuse(self) -> None:
        top = {id(s) for s in self.tree.body}
        for node in filter(defines, walk(self.tree)):
            if (problem := self.problem(node, id(node) in top)) is not None:
                self.given.errors.record(problem)
                node.decorator_list = []
            if not isinstance(node, ast.ClassDef):
                for wrong in marked_defaults(node, self.opened, self.values.get):
                    self.given.errors.record(wrong)

    def guard(self) -> None:
        hidden = functions_by_name(self.tree.body)
        later, receivers = set[int](), Receivers(self.tree, every=True)
        for at, s in enumerate(self.tree.body):
            node = hidden.get(lent(s) or "")
            waits = [] if node is None else names_defined_later(node, receivers, at)
            if node is None or not waits:
                continue
            position, name = max(waits)
            later.add(position)
            check = step("defined", constants_at([str(position), self.written(name)], node), node)
            node.body.insert(int(is_docstring(node.body[0])), placed(ast.Expr(check), node))
        body = self.tree.body
        self.tree.body = [part for at, s in enumerate(body) for part in ([s, passed(at, s)] if at in later else [s])]


def passed(mark: int, at: ast.stmt) -> ast.stmt:
    return placed(ast.Expr(step("passed", constants_at([str(mark)], at), at)), at)


def write_decorated(tree: ast.Module, given: Expansion) -> None:
    names = {name for s in tree.body if loads_package(assigned_value(s)) and (name := assigned_name(s))}
    if not names:
        return
    listed = {vars(s).get("file"): names_in(s) for s in tree.body if declares_exports(s) and s.lineno}
    found = Decorated(tree, given, names, listed=listed)
    found.find_kept()
    found.refuse()
    tree.body = [part for s in tree.body for part in found.rewritten(s)]
    found.guard()
