import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.asyncio.loop_forms import CHILDREN, LOOPS, MODULE, SPAWNS
from typethon.libraries.asyncio.prelude import IMPORTS, NAMES, prelude
from typethon.libraries.asyncio.process_prelude import LOOP, LOOP_IMPORTS, LOOP_SOURCE, PROCESS, PROCESS_SOURCE
from typethon.libraries.asyncio.stream_forms import STREAM_CALLS, StreamForms
from typethon.libraries.asyncio.stream_prelude import CLASSES, SERVERS, STREAM_NAMES, STREAMS, WAITING
from typethon.libraries.asyncio.stream_prelude import IMPORTS as STREAM_IMPORTS
from typethon.middle.natives import built
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.calls import sole_arg, sole_argument
from typethon.syntax.expressions import is_none
from typethon.syntax.import_forms import (
    defined_names,
    defining_statement,
    module_named,
    reads_module,
    unfold_imports,
)
from typethon.syntax.new_nodes import called, part_of
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer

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
TIMER, BOUNDED = RENAMED["timeout"], RENAMED["BoundedSemaphore"]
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


class Rewriter(StreamForms):
    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if not (reads_module(node.value, MODULE) and node.attr in RENAMED):
            return super().visit_Attribute(node)
        self.used.add(RENAMED[node.attr])
        if node.attr == "timeout":
            self.refuse(node, TIMEOUT, TIMEOUT_FIX)
        return placed(ast.Name(RENAMED[node.attr], node.ctx), node)

    def asyncio_gather(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        star = sole_arg(node)
        if isinstance(star, ast.Starred) and isinstance(star.value, ast.ListComp):
            made = star.value
            if isinstance(made.elt, ast.Call):
                create = part_of(module_named(MODULE, made.elt), "create_task", made.elt)
                made.elt = placed(ast.Call(create, [made.elt], []), made.elt)
        return node

    def asyncio_timeout(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        self.used.add(TIMER)
        delay = sole_argument(node)
        if delay is None:
            self.refuse(node, "`asyncio.timeout` takes the seconds to wait, or None", TIMEOUT_FIX)
            return node
        if is_none(delay):
            args: list[ast.expr] = [placed(ast.Constant(0.0), delay), placed(ast.Constant(True), delay)]
        else:
            args = [called("float", [delay], delay)]
        return called(TIMER, args, node)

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
        given = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "value"), None)
        value = given if given is not None else placed(ast.Constant(1), node)
        return called(BOUNDED, [value, placed(ast.Constant(True), node)], node)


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


def check_names(tree: ast.Module, errors: Diagnostics) -> None:
    for name in sorted(defined_names(tree) & {*NAMES, *WIRED}):
        node = defining_statement(tree, name)
        with errors.within():
            raise error_at(node, Code.NAME_CONFLICT, f"`{name}` is a name `asyncio` gives this program", NAME_FIX)


def collect_sync(tree: ast.Module, errors: Diagnostics) -> bool:
    unfold_imports(tree, MODULE, (*RENAMED, *CALLS), errors)
    rewriter = Rewriter(tree, errors)
    rewriter.visit(tree)
    if not rewriter.used:
        return False
    check_names(tree, errors)
    errors.shown |= {made: f"{MODULE}.{name}" for name, made in SHOWN.items()}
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
