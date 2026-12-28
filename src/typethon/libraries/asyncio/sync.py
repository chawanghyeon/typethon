import ast
from typing import TypeGuard

from typethon.diagnostics.errors import Diagnostics, help_only
from typethon.libraries.asyncio.loop_forms import CHILDREN, LOOPS, MODULE, RETURNED, SETTLED, SPAWNS
from typethon.libraries.asyncio.prelude import IMPORTS, prelude
from typethon.libraries.asyncio.process_prelude import LOOP, LOOP_IMPORTS, LOOP_SOURCE, PROCESS, PROCESS_SOURCE
from typethon.libraries.asyncio.stream_forms import STREAM_CALLS, StreamForms
from typethon.libraries.asyncio.stream_prelude import CLASSES, SERVERS, STREAM_NAMES, STREAMS, WAITING
from typethon.libraries.asyncio.stream_prelude import IMPORTS as STREAM_IMPORTS
from typethon.middle.natives import built
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.calls import sole_arg, sole_argument
from typethon.syntax.expressions import bool_literal, is_none, named
from typethon.syntax.import_forms import (
    module_named,
    reads_member,
    reads_module,
    unfold_imports,
)
from typethon.syntax.new_nodes import called, loaded, part_of
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, walk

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
    "TaskGroup": "AsyncioTaskGroup",
    **STREAM_NAMES,
    "AbstractEventLoop": LOOP,
}
BUILTIN_ERRORS = ("CancelledError", "TimeoutError")
PREPARED = "$prepared"
TIMER, BOUNDED = RENAMED["timeout"], RENAMED["BoundedSemaphore"]
FOREVER, CHECKED = "$forever", "$bounded"
BOUNDED_BASE, BOUNDED_MAKER = "AsyncioBoundedSemaphore", "AsyncioBounded"
TYPE_TESTS = ("isinstance", "issubclass", "cast", "TypeVar", "NewType")
CALLS = (*STREAM_CALLS, *LOOPS, *SPAWNS, CHILDREN)
WIRED = {*CLASSES, LOOP, PROCESS}
PLAIN = {name: made for name, made in RENAMED.items() if name != "BoundedSemaphore"}
SHOWN = {**PLAIN, "subprocess.Process": PROCESS}
TIMEOUT = "`asyncio.timeout` is used as `async with asyncio.timeout(seconds):`"
TIMEOUT_FIX = help_only("write `async with asyncio.timeout(seconds):` around the awaits")
GROUP = RENAMED["TaskGroup"]
GROUPED = "`asyncio.TaskGroup()` stands only in `async with asyncio.TaskGroup() as tg:`, which waits for its tasks"
GROUP_FIX = help_only("write `async with asyncio.TaskGroup() as tg:` around the calls of `tg.create_task`")
NAME_FIX = help_only("choose another name")


def settles(e: ast.expr) -> TypeGuard[ast.Call]:
    if not (isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and e.func.attr == "gather"):
        return False
    alone = len(e.keywords) == 1 and e.keywords[0].arg == RETURNED and bool_literal(e.keywords[0].value) is True
    return alone and reads_module(e.func.value, MODULE)


def given_values(node: ast.AST) -> list[ast.expr]:
    if isinstance(node, ast.Call) and not named(node.func, TYPE_TESTS):
        return [*node.args, *(k.value for k in node.keywords)]
    if isinstance(node, ast.arguments):
        return [*node.defaults, *(value for value in node.kw_defaults if value is not None)]
    if isinstance(node, ast.IfExp):
        return [node.body, node.orelse]
    if isinstance(node, ast.AnnAssign) and named(node.annotation, ("TypeAlias",)):
        return []
    return [node.value] if isinstance(node, ast.Return | ast.AnnAssign) and node.value is not None else []


class Rewriter(StreamForms):
    def __init__(self, tree: ast.Module, errors: Diagnostics, executable: bool) -> None:
        super().__init__(tree, errors, executable)
        self.makers = {e for node in walk(tree) for e in given_values(node)} if self.active else set[ast.expr]()

    def bounded(self, node: ast.expr, name: str) -> ast.expr:
        self.used.add(name)
        return loaded(name, node)

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        node.bases = [
            self.bounded(b, BOUNDED_BASE) if reads_member(b, MODULE, "BoundedSemaphore") else b for b in node.bases
        ]
        self.generic_visit(node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if not (reads_module(node.value, MODULE) and node.attr in RENAMED):
            return super().visit_Attribute(node)
        if node.attr == "BoundedSemaphore" and node in self.makers:
            return self.bounded(node, BOUNDED_MAKER)
        self.used.add(RENAMED[node.attr])
        if node.attr == "timeout":
            self.refuse(node, TIMEOUT, TIMEOUT_FIX)
        return placed(ast.Name(RENAMED[node.attr], node.ctx), node)

    def visit_Expr(self, node: ast.Expr) -> ast.stmt:
        waited = node.value
        if isinstance(waited, ast.Await) and settles(waited.value):
            call = waited.value
            settled = placed(ast.keyword(SETTLED, call.keywords[0].value), call.keywords[0])
            waited.value = placed(ast.Call(call.func, call.args, [settled]), call)
        self.generic_visit(node)
        return node

    def asyncio_gather(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        star = sole_arg(node)
        if isinstance(star, ast.Starred) and isinstance(star.value, ast.ListComp):
            made = star.value
            if isinstance(made.elt, ast.Call):
                create = part_of(module_named(MODULE, made.elt), PREPARED, made.elt)
                made.elt = placed(ast.Call(create, [made.elt], []), made.elt)
        return node

    def asyncio_timeout(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        self.used.add(TIMER)
        delay = sole_argument(node)
        if delay is None:
            self.refuse(node, "`asyncio.timeout` takes the seconds to wait, or None", TIMEOUT_FIX)
            return node
        if is_none(delay):
            zero, forever = placed(ast.Constant(0.0), delay), placed(ast.Constant(True), delay)
            return called(TIMER, [zero], node, **{FOREVER: forever})
        return called(TIMER, [called("float", [delay], delay)], node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> ast.stmt:
        self.entered |= {item.context_expr for item in node.items}
        return super().visit_AsyncWith(node)

    def asyncio_TaskGroup(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        self.used.add(GROUP)
        if node not in self.entered or node.args or node.keywords:
            self.refuse(node, GROUPED, GROUP_FIX)
            return node
        return called(GROUP, [], node)

    def asyncio_BoundedSemaphore(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        self.used.add(BOUNDED)
        node.func = loaded(BOUNDED, f)
        node.keywords.append(placed(ast.keyword(CHECKED, placed(ast.Constant(True), node)), node))
        return node


def sources(used: set[str]) -> str:
    imports, parts = [IMPORTS], [prelude(used)]
    if used & WIRED:
        imports += [STREAM_IMPORTS]
        parts += [WAITING]
    if used & {*CLASSES, PROCESS}:
        parts += [STREAMS]
    if used & set(CLASSES):
        parts += [SERVERS]
    if PROCESS in used:
        parts += [PROCESS_SOURCE]
    if LOOP in used:
        imports += [LOOP_IMPORTS]
        parts += [LOOP_SOURCE]
    return "".join(imports) + "\n\n".join(parts)


def collect_sync(tree: ast.Module, errors: Diagnostics, executable: bool) -> bool:
    unfold_imports(tree, MODULE, (*RENAMED, *CALLS), errors)
    rewriter = Rewriter(tree, errors, executable)
    rewriter.visit(tree)
    if not rewriter.used:
        return False
    errors.shown |= {made: f"{MODULE}.{name}" for name, made in SHOWN.items()}
    errors.shown |= dict.fromkeys((BOUNDED_BASE, BOUNDED_MAKER), f"{MODULE}.BoundedSemaphore")
    errors.settle(tree)
    at = after_imports(tree.body)
    anchor = anchor_of(tree.body[at:] or tree.body)
    tree.body[at:at] = built(sources(rewriter.used), anchor)
    return True


class BuiltinErrors(Transformer):
    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if node.attr in BUILTIN_ERRORS and reads_module(node.value, MODULE):
            return placed(ast.Name(node.attr, node.ctx), node)
        self.generic_visit(node)
        return node
