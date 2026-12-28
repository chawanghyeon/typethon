import ast
from collections.abc import Collection

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.library import Expansion, Forms, Template
from typethon.resolve.rebound import changing_reads
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.calls import sole_arg, starred
from typethon.syntax.expressions import dotted_name
from typethon.syntax.import_forms import imports_module, module_named, reads_member, reads_module, rewrites_module
from typethon.syntax.new_nodes import KeptValues, called_method, lambda_of, loaded
from typethon.syntax.scopes import holder, scope_table, scopes_in
from typethon.syntax.walk import Transformer

MODULE = "atexit"
REGISTER, UNREGISTER = "register", "unregister"
RUNNER = "run_handlers"
STATEMENT = "`atexit.register` is written as a statement or as the decorator `@atexit.register`"
STATEMENT_ADVICE = "write `atexit.register(function)` on a line of its own, and name the function where it is needed"
SHAPE = "`atexit.register` takes a function, then the arguments of its call, each written out"
SHAPE_ADVICE = "write `atexit.register(function, first, name=second)`, or a lambda that calls the function"
REMOVED = "`atexit.unregister` takes a function that is defined at the top level of the program"
REMOVED_ADVICE = "name the function given to `atexit.register`"
HELD = "`{name}` is a variable that holds a function, and `atexit.unregister` finds a function by its name only"
HELD_ADVICE = "register the function by its own name, or a lambda that calls `{name}`, which `unregister` never removes"
OUTSIDE = (
    "an extension module does not end the program, so it registers no function for its end",
    "register the function in the Python program that imports the module",
)
SERVED = (
    "a served app ends with its lifespan, not with `atexit`",
    "write what runs at the end after the `yield` of the function given as `lifespan=`",
)


class Kept(Forms):
    def template(self, copies: Collection[str]) -> Template | None:
        return Template(RUNNER, (), frozenset(), lambda stmt, names, renames: [])


def definition_sites(tree: ast.Module) -> dict[ast.AST, list[ast.AST]]:
    found: dict[ast.AST, list[ast.AST]] = {}
    for scope in scopes_in(scope_table(tree)):
        for read in scope.reads:
            home = holder(scope, read.id)
            if home is not None:
                found[read] = home.sites[read.id]
    return found


class AtexitForms(Transformer):
    def __init__(self, tree: ast.Module, errors: Diagnostics) -> None:
        self.functions: set[ast.AST] = {s for s in tree.body if isinstance(s, ast.FunctionDef)}
        self.sites = definition_sites(tree)
        self.direct: set[ast.AST] = set()
        self.held: list[ast.Name] = []
        self.removed: set[str] = set()
        self.errors = errors
        self.kept = KeptValues("atexit_given", errors.shown, changing_reads(tree))

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt | list[ast.stmt]:
        marks = [d for d in node.decorator_list if reads_member(d, MODULE, REGISTER)]
        node.decorator_list = [d for d in node.decorator_list if d not in marks]
        self.generic_visit(node)
        if not marks:
            return node
        calls = [placed(ast.Call(d, [loaded(node.name, d)], []), d) for d in marks]
        for call in calls:
            self.sites[call.args[0]] = [node]
        return [node, *(step for call in calls for step in self.registered(call, call))]

    def visit_Expr(self, node: ast.Expr) -> ast.stmt | list[ast.stmt]:
        self.visit_given(node.value)
        call = node.value
        if isinstance(call, ast.Call) and reads_member(call.func, MODULE, REGISTER):
            return self.registered(call, node)
        node.value = self.visit(call)
        return node

    def visit_given(self, call: ast.expr) -> None:
        if isinstance(call, ast.Call) and reads_member(call.func, MODULE, REGISTER):
            call.args = [self.visit(a) for a in call.args]
            call.keywords = [self.visit(k) for k in call.keywords]

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.direct.add(node.func)
        if not reads_member(node.func, MODULE, UNREGISTER):
            self.generic_visit(node)
            return node
        given = sole_arg(node)
        if not isinstance(given, ast.Name) or not self.functions.issuperset(self.sites.get(given, [given])):
            self.errors.unsupported(node, REMOVED, REMOVED_ADVICE)
            return node
        self.removed.add(given.id)
        self.direct.add(given)
        node.args = [placed(ast.Constant(given.id), given)]
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if reads_module(node.value, MODULE) and node.attr == REGISTER:
            self.errors.unsupported(node, STATEMENT, STATEMENT_ADVICE)
        self.generic_visit(node)
        return node

    def is_method(self, function: ast.expr) -> bool:
        return isinstance(function, ast.Attribute) and dotted_name(function) is not None

    def shown(self, function: ast.expr) -> str:
        if not isinstance(function, ast.Name):
            return source_text(function)
        self.direct.add(function)
        sites = self.sites.get(function, [])
        if self.functions.issuperset(sites):
            return function.id
        if any(isinstance(s, ast.Name | ast.arg) for s in sites):
            self.held.append(function)
        return f"<locals>.{function.id}"

    def uncertain(self) -> list[ast.Name]:
        values = [n for n in self.sites if isinstance(n, ast.Name) and n.id in self.removed and n not in self.direct]
        return self.held if any(self.functions.issuperset(self.sites[n]) for n in values) else []

    def registered(self, call: ast.Call, at: ast.AST) -> list[ast.stmt]:
        if not call.args or starred(call.args) or any(k.arg is None for k in call.keywords):
            self.errors.unsupported(call, SHAPE, SHAPE_ADVICE)
            return [placed(ast.Pass(), at)]
        function, *rest = call.args
        given, keywords = self.kept.arguments(rest, call.keywords)
        shown = self.shown(function)
        if not isinstance(function, ast.Lambda) or given or keywords:
            called = function if self.is_method(function) else self.kept.value(function)
            function = lambda_of(function, [], placed(ast.Call(called, given, keywords), call))
        named = placed(ast.Constant(shown), function)
        made = called_method(module_named(MODULE, call), REGISTER, [named, function], call)
        return [*self.kept.taken(), placed(ast.Expr(made), at)]


def lower_atexit(tree: ast.Module, given: Expansion) -> None:
    if not imports_module(tree, MODULE):
        return
    rewriter = AtexitForms(tree, given.errors)
    if not rewrites_module(tree, MODULE, (REGISTER, UNREGISTER), rewriter, given.errors):
        return
    for name in rewriter.uncertain():
        given.errors.unsupported(name, HELD.format(name=name.id), HELD_ADVICE.format(name=name.id))
    given.errors.settle(tree)
    if given.program_only(tree, MODULE, OUTSIDE, SERVED):
        given.called.add(f"_{MODULE}_{RUNNER}")
