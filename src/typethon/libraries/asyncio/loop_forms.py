import ast
from collections.abc import Callable, Mapping

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, Fix, error_at, help_only
from typethon.libraries.asyncio.process_prelude import LOOP, MODES, PROCESS
from typethon.middle.natives import built
from typethon.syntax.arguments import by_position, given_arguments, positional_defaults, with_defaults
from typethon.syntax.astutil import placed
from typethon.syntax.calls import starred, visit_arguments
from typethon.syntax.declarations import functions_in
from typethon.syntax.expressions import visited
from typethon.syntax.import_forms import imports_module, module_named, reads_member, reads_module
from typethon.syntax.new_nodes import assigning, called, loaded, part_of
from typethon.syntax.statements import assigned_name, assigned_value
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import Transformer, walk

MODULE, CHILDREN = "asyncio", "subprocess"
LOOPS = ("get_running_loop", "get_event_loop")
ON_ASYNCIO = ("create_task", "run_in_executor")
RETURNED, SETTLED = "return_exceptions", "$settled"
SPAWNS = ("create_subprocess_exec", "create_subprocess_shell")
SHELL = ("/bin/sh", "-c")
LIMIT = 65536
CHILD_NAMES = "`PIPE`, `STDOUT`, `DEVNULL` and `Process`"
STREAMS = {"stdin": None, "stdout": None, "stderr": None, "limit": LIMIT}
SPAWNED = {**STREAMS, "cwd": None, "env": None, "start_new_session": False}
SIGNAL_FIX = help_only("write `loop.add_signal_handler(signal.SIGTERM, stop.set)`, its arguments after the function")
IN_MODULE = "a module leaves the signals of the process to the Python program that imports it"
IN_MODULE_FIX = help_only("handle the signal in that program: Ctrl-C cancels the coroutine that `asyncio.run` runs")
Form = Callable[[ast.Call, ast.Attribute], ast.expr]


def gives_loop(e: ast.expr | None) -> bool:
    return isinstance(e, ast.Call) and any(reads_member(e.func, MODULE, name) for name in LOOPS)


def loop_names(tree: ast.Module) -> set[str | None]:
    return {assigned_name(n) for n in walk(tree) if gives_loop(assigned_value(n))}


class LoopForms(Transformer):
    def __init__(self, tree: ast.Module, errors: Diagnostics, executable: bool) -> None:
        self.errors = errors
        self.executable = executable
        self.used: set[str] = set()
        self.added: list[ast.stmt] = []
        self.entered: set[ast.expr] = set()
        self.count = 0
        self.active = imports_module(tree, MODULE)
        self.takes_input = imports_module(tree, "sys")
        self.loops = loop_names(tree)
        self.defined = {f.name for f in functions_in(tree)}

    def refuse(self, node: ast.AST, message: str, fix: Fix | None = None) -> None:
        with self.errors.within():
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, fix)

    def fresh(self, stem: str, label: str) -> str:
        self.count += 1
        name = f"$asyncio_{stem}{self.count}"
        self.errors.shown[name] = label
        return name

    def visit(self, node: ast.AST) -> ast.AST | list[ast.stmt]:
        if not isinstance(node, ast.stmt):
            return super().visit(node)
        outer, self.added = self.added, []
        made = super().visit(node)
        added, self.added = self.added, outer
        return [*added, made] if added else made

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if not reads_member(node.value, MODULE, CHILDREN):
            self.generic_visit(node)
            return node
        if node.attr in MODES:
            return placed(ast.Constant(MODES[node.attr]), node)
        if node.attr != "Process":
            self.refuse(node, f"`asyncio.subprocess` gives {CHILD_NAMES}, not `{node.attr}`")
        self.used.add(PROCESS)
        return loaded(PROCESS, node)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        f = node.func
        form = self.form_of(f) if isinstance(f, ast.Attribute) and self.active else None
        if form is None or not isinstance(f, ast.Attribute):
            self.generic_visit(node)
            return node
        visit_arguments(self, node)
        return form(node, f)

    def form_of(self, f: ast.Attribute) -> Form | None:
        if reads_module(f.value, MODULE):
            return getattr(self, f"asyncio_{f.attr}", None)
        if f.attr in ON_ASYNCIO and self.is_loop(f.value):
            return self.on_asyncio
        return None if f.attr in self.defined else getattr(self, f"method_{f.attr}", None)

    def is_loop(self, e: ast.expr) -> bool:
        return gives_loop(e) or (isinstance(e, ast.Name) and e.id in self.loops)

    def on_asyncio(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        f.value = module_named(MODULE, f.value)
        return node

    def loop(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        self.used.add(LOOP)
        return called(LOOP, node.args, node)

    asyncio_get_running_loop = asyncio_get_event_loop = loop

    def kept(self, value: ast.expr, label: str) -> ast.expr:
        if isinstance(value, ast.Name | ast.Constant):
            return value
        name = self.fresh("given", label)
        self.added.append(assigning(name, value, value))
        return loaded(name, value)

    def method_add_signal_handler(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        label = "add_signal_handler"
        if not self.executable:
            self.refuse(node, IN_MODULE, IN_MODULE_FIX)
            return node
        if len(node.args) < 2 or node.keywords or starred(node.args):
            self.refuse(node, f"`{label}` takes a signal, a function and the arguments of its call", SIGNAL_FIX)
            return node
        sig, callback, *rest = node.args
        if isinstance(callback, ast.Attribute):
            callback.value = self.kept(callback.value, label)
        given = [self.kept(a, label) for a in rest]
        name, number = self.fresh("signalled", label), self.fresh("signal", label)
        [made] = built(f"def {name}({number}: int) -> None:\n    pass\n", node)
        assert isinstance(made, ast.FunctionDef)
        swap = Replaced({sig.id: loaded(number, sig)} if isinstance(sig, ast.Name) else {})
        body = answered(callback, [swap.visit(a) for a in given], swap)
        made.body = [placed(ast.Expr(body), body)]
        self.added.append(made)
        node.args = [sig, loaded(name, callback)]
        node.func = part_of(visited(self, f.value), label, f)
        return node

    def given(
        self, node: ast.Call, params: Mapping[str, int | None], label: str, needed: tuple[str, ...] = ()
    ) -> dict[str, ast.expr] | None:
        with self.errors.within():
            found = given_arguments(node, tuple(params), label)
            for name in needed:
                if name not in found:
                    raise error_at(node, Code.INVALID_ARGUMENTS, f"`{label}` needs a `{name}` here")
            return with_defaults(found, params, node)
        return None

    def spawned(self, node: ast.Call, command: list[ast.expr], label: str) -> ast.expr:
        self.used.add(PROCESS)
        given = self.given(placed(ast.Call(node.func, [], node.keywords), node), SPAWNED, label)
        if given is None:
            return node
        listed = placed(ast.List(command, ast.Load()), node)
        return called("$asyncio_spawn", [listed, *(given[name] for name in SPAWNED)], node)

    def asyncio_create_subprocess_exec(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        return self.spawned(node, node.args, f"{MODULE}.{f.attr}")

    def asyncio_create_subprocess_shell(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        shell = [placed(ast.Constant(part), node) for part in SHELL]
        return self.spawned(node, [*shell, *node.args], f"{MODULE}.{f.attr}")


def answered(callback: ast.expr, given: list[ast.expr], swap: Replaced) -> ast.expr:
    if not isinstance(callback, ast.Lambda):
        return placed(ast.Call(callback, given, []), callback)
    defaults = positional_defaults(callback.args)
    values = {param.arg: swap.visit(value) for param, value in defaults if value is not None}
    values |= by_position(defaults, given)
    return Replaced(values).visit(callback.body)
