import ast
import signal

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.limits import AS_INT, Waits
from typethon.middle.natives import native_table
from typethon.middle.types import BOOL, NONE
from typethon.syntax.astutil import placed
from typethon.syntax.calls import sole_arg, visit_arguments
from typethon.syntax.import_forms import (
    imports_module,
    local_name,
    reads_member,
    reads_module,
    taken_aliases,
    unfold_imports,
)
from typethon.syntax.imports import loads_from
from typethon.syntax.new_nodes import called, loaded
from typethon.syntax.walk import Transformer

MODULE = "signal"
SIGNALS = "system/signals.h"
NATIVES = native_table({"signal_set": ((AS_INT, BOOL), Waits(NONE)), "signal_raise": ((AS_INT,), NONE)}, (SIGNALS,))
NUMBERS = {s.name: s.value for s in signal.Signals}
CHOICES = {"SIG_IGN": True, "SIG_DFL": False}
STATEMENT = "`signal.signal` is written as a statement, with a signal and `signal.SIG_IGN` or `signal.SIG_DFL`"
HANDLER = (
    "`signal.signal` takes `signal.SIG_IGN` or `signal.SIG_DFL`: a handler runs between any two statements, "
    "where the borrow checker cannot see it"
)
HANDLER_ADVICE = (
    "call `asyncio.get_running_loop().add_signal_handler(...)`, whose function runs between two steps of the event loop"
)


def frame_names(tree: ast.Module) -> set[str]:
    aliases = [a for s in tree.body if loads_from(s, ("types",)) for a in s.names]
    return {local_name(a) for a in aliases if a.name == "FrameType"}


class SignalForms(Transformer):
    def __init__(self, errors: Diagnostics, frames: set[str]) -> None:
        self.errors = errors
        self.frames = frames

    def visit_Expr(self, node: ast.Expr) -> ast.stmt:
        call = node.value
        if isinstance(call, ast.Call) and reads_member(call.func, MODULE, "signal"):
            node.value = self.chosen(call)
            return node
        self.generic_visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if reads_member(node.func, MODULE, "signal"):
            if self.choice(node) is not None:
                self.errors.unresolved(node.func, STATEMENT)
            return node
        if reads_member(node.func, MODULE, "raise_signal") and sole_arg(node) is not None:
            visit_arguments(self, node)
            return called("$native_signal_raise", node.args, node)
        self.generic_visit(node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if not reads_module(node.value, MODULE):
            self.generic_visit(node)
            return node
        if node.attr in NUMBERS:
            return placed(ast.Constant(NUMBERS[node.attr]), node)
        if node.attr == "Signals":
            return loaded("int", node)
        said = STATEMENT if node.attr in ("signal", *CHOICES) else f"typethon has no `{MODULE}.{node.attr}`"
        self.errors.unresolved(node, said)
        return node

    def choice(self, call: ast.Call) -> str | None:
        given = call.args[1] if len(call.args) == 2 and not call.keywords else ast.Constant(None)
        choice = next((name for name in CHOICES if reads_member(given, MODULE, name)), None)
        if choice is None:
            self.errors.unsupported(call, HANDLER, HANDLER_ADVICE)
        if isinstance(given, ast.Name):
            self.errors.refused |= {given.id, *self.frames}
        return choice

    def chosen(self, call: ast.Call) -> ast.expr:
        choice = self.choice(call)
        if choice is None:
            return call
        ignored = placed(ast.Constant(CHOICES[choice]), call)
        return called("$native_signal_set", [self.visit(call.args[0]), ignored], call)


def lower_signals(tree: ast.Module, errors: Diagnostics) -> None:
    if not imports_module(tree, MODULE):
        return
    unfold_imports(tree, MODULE, {a.name for s in tree.body if loads_from(s, (MODULE,)) for a in s.names}, errors)
    SignalForms(errors, frame_names(tree)).visit(tree)
    errors.settle(tree)
    for stmt in tree.body:
        if isinstance(stmt, ast.Import):
            taken_aliases(stmt, lambda a: a.name == MODULE)
    tree.body = [s for s in tree.body if not isinstance(s, ast.Import) or s.names]
