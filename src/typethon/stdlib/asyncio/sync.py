import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, Fix, error_at, help_only
from typethon.middle.natives import built
from typethon.stdlib.asyncio.prelude import IMPORTS, NAMES, prelude
from typethon.syntax.astutil import after_imports, called, is_none, placed, sole_arg, sole_argument, visit_arguments
from typethon.syntax.import_forms import defined_names, defining_statement, unfold_imports

MODULE = "asyncio"
RENAMED = {
    "Lock": "AsyncioLock",
    "Event": "AsyncioEvent",
    "Condition": "AsyncioCondition",
    "Semaphore": "AsyncioSemaphore",
    "BoundedSemaphore": "AsyncioSemaphore",
    "Queue": "AsyncioQueue",
    "QueueEmpty": "AsyncioQueueEmpty",
    "QueueFull": "AsyncioQueueFull",
    "timeout": "AsyncioTimeout",
}
CALLED = {"timeout": "AsyncioTimeout", "BoundedSemaphore": "AsyncioSemaphore"}
TIMEOUT = "`asyncio.timeout` is used as `async with asyncio.timeout(seconds):`"
TIMEOUT_FIX = help_only("write `async with asyncio.timeout(seconds):` around the awaits")
NAME_FIX = help_only("choose another name")


def is_member(e: ast.expr, names: dict[str, str]) -> bool:
    return isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) and e.value.id == MODULE and e.attr in names


class Rewriter(ast.NodeTransformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors
        self.used: set[str] = set()

    def refuse(self, node: ast.AST, message: str, fix: Fix | None = None) -> None:
        with self.errors.within():
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, fix)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if not is_member(node, RENAMED):
            self.generic_visit(node)
            return node
        self.used.add(RENAMED[node.attr])
        if node.attr == "timeout":
            self.refuse(node, TIMEOUT, TIMEOUT_FIX)
        return placed(ast.Name(RENAMED[node.attr], node.ctx), node)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if is_member(node.func, {"gather": ""}):
            self.generic_visit(node)
            return self.spawning(node)
        if not is_member(node.func, CALLED):
            self.generic_visit(node)
            return node
        assert isinstance(node.func, ast.Attribute)
        self.used.add(CALLED[node.func.attr])
        visit_arguments(self, node)
        return self.timeout(node) if node.func.attr == "timeout" else self.bounded(node)

    def spawning(self, node: ast.Call) -> ast.Call:
        star = sole_arg(node)
        if isinstance(star, ast.Starred) and isinstance(star.value, ast.ListComp):
            made = star.value
            if isinstance(made.elt, ast.Call):
                create = placed(
                    ast.Attribute(placed(ast.Name(MODULE, ast.Load()), made.elt), "create_task", ast.Load()), made.elt
                )
                made.elt = placed(ast.Call(create, [made.elt], []), made.elt)
        return node

    def timeout(self, node: ast.Call) -> ast.expr:
        delay = sole_argument(node)
        if delay is None:
            self.refuse(node, "`asyncio.timeout` takes the seconds to wait, or None", TIMEOUT_FIX)
            return node
        if is_none(delay):
            args: list[ast.expr] = [placed(ast.Constant(0.0), delay), placed(ast.Constant(True), delay)]
        else:
            args = [called("float", [delay], delay)]
        return called(CALLED["timeout"], args, node)

    def bounded(self, node: ast.Call) -> ast.expr:
        given = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "value"), None)
        value = given if given is not None else placed(ast.Constant(1), node)
        return called(CALLED["BoundedSemaphore"], [value, placed(ast.Constant(True), node)], node)


def check_names(tree: ast.Module, errors: Diagnostics) -> None:
    for name in sorted(defined_names(tree) & set(NAMES)):
        node = defining_statement(tree, name)
        with errors.within():
            raise error_at(node, Code.NAME_CONFLICT, f"`{name}` is a name `asyncio` gives this program", NAME_FIX)


def collect_sync(tree: ast.Module, errors: Diagnostics) -> bool:
    unfold_imports(tree, MODULE, RENAMED)
    rewriter = Rewriter(errors)
    rewriter.visit(tree)
    if not rewriter.used:
        return False
    check_names(tree, errors)
    errors.abort_if_errors()
    at = after_imports(tree.body)
    anchor = tree.body[at] if at < len(tree.body) else tree.body[0]
    tree.body[at:at] = built(IMPORTS + prelude(rewriter.used), anchor)
    return True
