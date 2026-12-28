import ast
import builtins
from collections.abc import Container, Iterator, Set
from itertools import count

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.python_packages.objects import NAME
from typethon.middle.library import Expansion
from typethon.middle.natives import PREFIX
from typethon.middle.types import CATCH_ALL
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import is_none, string_literal
from typethon.syntax.flow import may_fall_off
from typethon.syntax.import_forms import reads_module
from typethon.syntax.new_nodes import assigning, called, constants_at, loaded
from typethon.syntax.scopes import (
    Comprehension,
    ComprehensionScopes,
    Function,
    assignments_of,
    comprehension_targets,
    scope_table,
)
from typethon.syntax.statements import assigned_name, assigned_value, caught_classes

COUNTED = {"len"}
TESTS = {"isinstance", "issubclass", "hasattr", "callable", "any", "all"}
MAKERS = {"list", "tuple", "set", "frozenset", "dict", "sorted", "reversed", "iter", "next", "zip", "enumerate"}
STORES = {"setattr", "delattr"}
READS = {"sum", "min", "max", "abs", "round", "divmod", "pow", "getattr", "type", "vars", "dir", "slice", "format"}
READ_HERE = {"__notes__", "__cause__", "__context__", "__suppress_context__", "add_note"}
BY_NAME = {"getattr", "hasattr", "vars", "dir"}
GIVEN = COUNTED | TESTS | MAKERS | READS | STORES


def loads_package(e: ast.expr | None) -> bool:
    return e is not None and (called_name(e) or "").startswith(f"{PREFIX}{NAME}_")


def step(name: str, args: list[ast.expr], at: ast.AST) -> ast.Call:
    return called(f"{PREFIX}{NAME}_{name}", args, at)


def opened_by(e: ast.expr, names: Container[str]) -> bool:
    if isinstance(e, ast.BinOp):
        return opened_by(e.left, names) or opened_by(e.right, names)
    if isinstance(e, ast.Attribute | ast.Subscript):
        return opened_by(e.value, names)
    if isinstance(e, ast.Call):
        return opened_by(e.func, names)
    return isinstance(e, ast.Name) and (e.id in names or e.id.startswith(f"{PREFIX}{NAME}_"))


def tail_blocks(body: list[ast.stmt]) -> Iterator[list[ast.stmt]]:
    yield body
    last = body[-1] if body else None
    if isinstance(last, ast.If | ast.With | ast.AsyncWith | ast.Try):
        after = getattr(last, "orelse", [])
        runs_on = [] if isinstance(last, ast.Try) and after else last.body
        for part in (runs_on, after, *(h.body for h in getattr(last, "handlers", []))):
            yield from tail_blocks(part)


def gives_nothing(returns: ast.expr | None) -> bool:
    return returns is None or is_none(returns)


class Forms(ComprehensionScopes):
    def __init__(self, tree: ast.Module, given: Expansion) -> None:
        self.names = {name for s in tree.body if loads_package(assigned_value(s)) and (name := assigned_name(s))}
        self.builtins = {name for name in GIVEN if hasattr(builtins, name)} - scope_table(tree).sites.keys()
        self.given, self.fresh, self.tails, self.raised = given, count(), set[int](), set[str]()
        self.around: list[tuple[set[str], set[str], set[str]]] = []

    def hide(self, names: Set[str]) -> None:
        self.around.append((self.names, self.builtins, self.raised))
        self.names, self.builtins, self.raised = self.names - names, self.builtins - names, self.raised - names

    def enter(self, node: Comprehension) -> None:
        self.hide(comprehension_targets(node))

    def leave(self) -> None:
        self.names, self.builtins, self.raised = self.around.pop()

    def scoped(self, node: Function) -> ast.AST:
        self.hide(scope_table(node).sites.keys())
        self.generic_visit(node)
        self.leave()
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
        if not gives_nothing(node.returns):
            self.tails |= {id(block[-1]) for block in tail_blocks(node.body) if block}
        return self.scoped(node)

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_Lambda = scoped

    def opened(self, e: ast.expr) -> bool:
        return opened_by(e, self.names)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.AST:
        outer, names = self.raised, {node.name} if node.name is not None else set[str]()
        kept = any(assignments_of(node.body, name) for name in names)
        outside = any(map(self.opened, caught_classes(node)))
        self.raised = outer | names if outside and not kept else outer - names
        self.generic_visit(node)
        self.raised = outer
        return node

    def as_raised(self, e: ast.expr) -> ast.expr:
        return step("raised", [e], e) if isinstance(e, ast.Name) and e.id in self.raised else e

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        self.generic_visit(node)
        if node.attr not in READ_HERE:
            node.value = self.as_raised(node.value)
        return node

    def replaced(self, f: ast.expr) -> list[str]:
        if isinstance(f, ast.Attribute) and f.attr == "deepcopy" and reads_module(f.value, "copy"):
            return ["copy", f.attr]
        if isinstance(f, ast.Attribute) and f.attr == "run" and reads_module(f.value, "asyncio"):
            return ["asyncio", f.attr]
        return ["builtins", f.id] if isinstance(f, ast.Name) and f.id in self.builtins else []

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        names = self.replaced(node.func)
        if names and (names[-1] in BY_NAME or any(map(self.opened, node.args))):
            node.args = [self.as_raised(a) for a in node.args]
        if not names or not any(map(self.opened, [*node.args, *(k.value for k in node.keywords)])):
            return node
        function = step("member", constants_at(names, node), node)
        made = placed(ast.Call(loaded(f"{PREFIX}{NAME}_call", node), [function, *node.args], node.keywords), node)
        if names[-1] in COUNTED:
            return called("int", [made], node)
        return called("bool", [made], node) if names[-1] in TESTS else made

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        self.generic_visit(node)
        target = node.targets[0]
        if len(node.targets) > 1 or not isinstance(target, ast.Attribute | ast.Subscript) or not self.opened(target):
            return node
        if isinstance(target, ast.Attribute):
            stored = step("set_attribute", [*constants_at([target.attr], node), node.value, target.value], node)
        else:
            stored = step("set_item", [node.value, target.value, target.slice], node)
        return placed(ast.Expr(stored), node)

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        self.generic_visit(node)
        template = isinstance(node.op, ast.Mod) and string_literal(node.left) is not None
        if not template or not self.opened(node.right):
            return node
        return called("str", [step("Mod", [node.left, node.right], node)], node)

    def visit_Raise(self, node: ast.Raise) -> ast.AST | list[ast.stmt]:
        self.generic_visit(node)
        if node.exc is None or not self.opened(node.exc):
            return node
        made = step("made", [node.exc], node.exc)
        ended = placed(ast.Raise(called("RuntimeError", [], node), None), node)
        if node.cause is None:
            return [placed(ast.Expr(step("thrown", [made], node.exc)), node), ended]
        number = next(self.fresh)
        error, name = f"$made{number}", f"$thrown{number}"
        thrown: ast.stmt = placed(ast.Expr(step("thrown", [loaded(error, node)], node.exc)), node)
        again = placed(ast.Raise(loaded(name, node), node.cause), node)
        handler = placed(ast.ExceptHandler(loaded(CATCH_ALL, node), name, [again]), node)
        return [assigning(error, made, node), placed(ast.Try([thrown, ended], [handler], [], []), node)]

    def visit_With(self, node: ast.With | ast.AsyncWith) -> ast.AST | list[ast.stmt]:
        first, *rest = node.items
        if rest:
            inner: ast.stmt = placed(type(node)(rest, node.body), node)
            self.tails |= {id(inner)} if id(node) in self.tails else set()
            node.items = [first]
            node.body = [inner]
        self.generic_visit(node)
        if not self.opened(first.context_expr):
            return node
        with self.given.errors.within():
            return self.entered(node, first)
        return node

    visit_AsyncWith = visit_With

    def entered(self, node: ast.With | ast.AsyncWith, item: ast.withitem) -> list[ast.stmt]:
        if item.optional_vars is not None:
            raise error_at(
                item.optional_vars,
                Code.PACKAGE_OBJECT,
                "the name of this `with` would hold an object of a Python package",
                help_only("leave out `as` if the body does not need it, or do this in a Python file"),
            )
        number = next(self.fresh)
        manager, failed, caught = f"$manager{number}", f"$failed{number}", f"$caught{number}"
        ends = id(node) in self.tails and not may_fall_off(node.body)
        waits = isinstance(node, ast.AsyncWith)
        asked = step("leaving" if waits else "left", [loaded(manager, node), loaded(caught, node)], node)
        left = called("bool", [placed(ast.Await(asked), node)], node) if waits else asked
        again: ast.stmt = placed(ast.Raise(None, None), node)
        hidden = placed(ast.If(placed(ast.UnaryOp(ast.Not(), left), node), [again], []), node)
        noted = assigning(failed, placed(ast.Constant(True), node), node)
        lost = [placed(ast.Expr(step("lost", [], node)), node), placed(ast.Raise(None, None), node)] if ends else []
        handler = placed(ast.ExceptHandler(loaded(CATCH_ALL, node), caught, [noted, hidden, *lost]), node)
        body = placed(ast.Try(node.body, [handler], [], []), node)
        closed = self.reached("ending" if waits else "closed", manager, node)
        unless = placed(ast.If(placed(ast.UnaryOp(ast.Not(), loaded(failed, node)), node), [closed], []), node)
        return [
            assigning(manager, step("held" if waits else "entered", [item.context_expr], node), node),
            *([self.reached("entering", manager, node)] if waits else []),
            assigning(failed, placed(ast.Constant(False), node), node),
            placed(ast.Try([body], [], [], [unless]), node),
        ]

    def reached(self, name: str, manager: str, node: ast.With | ast.AsyncWith) -> ast.stmt:
        call: ast.expr = step(name, [loaded(manager, node)], node)
        waits = isinstance(node, ast.AsyncWith)
        return placed(ast.Expr(placed(ast.Await(call), node) if waits else call), node)


def write_forms(tree: ast.Module, given: Expansion) -> None:
    forms = Forms(tree, given)
    if forms.names:
        forms.visit(tree)
