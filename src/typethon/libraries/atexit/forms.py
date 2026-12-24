import ast
from collections.abc import Collection

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.library import Expansion, Forms, Template
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.calls import sole_arg, starred
from typethon.syntax.expressions import dotted_name
from typethon.syntax.import_forms import module_named, reads_member, reads_module, rewrites_module
from typethon.syntax.new_nodes import assigning, called_method, lambda_of, loaded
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


class AtexitForms(Transformer):
    def __init__(self, functions: set[str], errors: Diagnostics) -> None:
        self.functions = functions
        self.errors = errors
        self.count = 0

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt | list[ast.stmt]:
        marks = [d for d in node.decorator_list if reads_member(d, MODULE, REGISTER)]
        node.decorator_list = [d for d in node.decorator_list if d not in marks]
        self.generic_visit(node)
        if not marks:
            return node
        calls = [placed(ast.Call(d, [loaded(node.name, d)], []), d) for d in marks]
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
        if not reads_member(node.func, MODULE, UNREGISTER):
            self.generic_visit(node)
            return node
        given = sole_arg(node)
        if not isinstance(given, ast.Name) or given.id not in self.functions:
            self.errors.unsupported(node, REMOVED, REMOVED_ADVICE)
            return node
        node.args = [placed(ast.Constant(given.id), given)]
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if reads_module(node.value, MODULE) and node.attr == REGISTER:
            self.errors.unsupported(node, STATEMENT, STATEMENT_ADVICE)
        self.generic_visit(node)
        return node

    def registered(self, call: ast.Call, at: ast.AST) -> list[ast.stmt]:
        if not call.args or starred(call.args) or any(k.arg is None for k in call.keywords):
            self.errors.unsupported(call, SHAPE, SHAPE_ADVICE)
            return [placed(ast.Pass(), at)]
        steps: list[ast.stmt] = []
        function, *rest = call.args
        given = [self.kept(a, steps) for a in rest]
        keywords = [placed(ast.keyword(k.arg, self.kept(k.value, steps)), k) for k in call.keywords]
        shown = function.id if isinstance(function, ast.Name) else source_text(function)
        if not isinstance(function, ast.Lambda) or given or keywords:
            called = function if dotted_name(function) is not None else self.kept(function, steps)
            function = lambda_of(function, [], placed(ast.Call(called, given, keywords), call))
        named = placed(ast.Constant(shown), function)
        made = called_method(module_named(MODULE, call), REGISTER, [named, function], call)
        return [*steps, placed(ast.Expr(made), at)]

    def kept(self, value: ast.expr, steps: list[ast.stmt]) -> ast.expr:
        if isinstance(value, ast.Name | ast.Constant):
            return value
        self.count += 1
        name = f"atexit_given{self.count}"
        self.errors.shown[name] = source_text(value)
        steps.append(assigning(name, value, value))
        return loaded(name, value)


def lower_atexit(tree: ast.Module, given: Expansion) -> None:
    functions = {s.name for s in tree.body if isinstance(s, ast.FunctionDef)}
    rewriter = AtexitForms(functions, given.errors)
    if not rewrites_module(tree, MODULE, (REGISTER, UNREGISTER), rewriter, given.errors):
        return
    if given.program_only(tree, MODULE, OUTSIDE, SERVED):
        given.called.add(f"_{MODULE}_{RUNNER}")
