import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Diagnostics, Fix, error_at, help_only, replaced
from typethon.syntax.arguments import only_positional
from typethon.syntax.astutil import placed, relocated, tree_text, write_as
from typethon.syntax.declarations import functions_by_name
from typethon.syntax.expressions import named
from typethon.syntax.import_forms import imports_module, reads_member, unfold_imports
from typethon.syntax.names import untaken
from typethon.syntax.new_nodes import KeptValues, loaded
from typethon.syntax.scopes import bound_in, scope_table
from typethon.syntax.statements import assigned_name, assigned_value
from typethon.syntax.walk import Transformer, copied, own_nodes, walk

MODULE, PARTIAL = "functools", "partial"
VALUE = "$partial"
Function = ast.FunctionDef | ast.AsyncFunctionDef


def is_partial(e: ast.expr | None) -> bool:
    return isinstance(e, ast.Call) and reads_member(e.func, MODULE, PARTIAL) and bool(e.args)


def partial_call(node: ast.Call, params: list[str]) -> ast.Call:
    given = [*node.args[1:], *(ast.Name(p, ast.Load()) for p in params)]
    return ast.Call(node.args[0], given, node.keywords)


def stored_once(function: Function) -> set[str]:
    return {name for name, places in scope_table(function).sites.items() if len(places) == 1}


class Partials(Transformer):
    def __init__(self, tree: ast.Module, errors: Diagnostics) -> None:
        self.errors = errors
        self.functions = functions_by_name(tree.body)
        self.methods: dict[str, Function] = {}
        self.around: list[Function] = []
        self.kept = KeptValues(VALUE, errors.shown)

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.methods = functions_by_name(node.body)
        self.generic_visit(node)
        self.methods = {}
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt:
        return self.function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.stmt:
        return self.function(node)

    def function(self, node: Function) -> Function:
        self.around.append(node)
        self.generic_visit(node)
        self.around.pop()
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        name, value = assigned_name(node), assigned_value(node)
        if name is None or not self.around or not isinstance(value, ast.Call) or not is_partial(value):
            return node
        function = self.around[-1]
        if name not in stored_once(function) or name in bound_in(function)[1]:
            return node
        with self.errors.within():
            return self.nested(node, name, value)
        return []

    def function_of(self, e: ast.expr) -> tuple[Function | None, int]:
        if isinstance(e, ast.Attribute) and self.around[0].args.args and self.methods:
            receiver = self.around[0].args.args[0].arg
            return self.methods.get(e.attr) if named(e.value, (receiver,)) else None, 1
        return self.functions.get(e.id) if isinstance(e, ast.Name) else None, 0

    def target(self, e: ast.expr) -> tuple[list[ast.arg], list[ast.expr]] | None:
        found, skipped = self.function_of(e)
        if found is None or not only_positional(found.args) or found.decorator_list:
            return None
        return found.args.args[skipped:], found.args.defaults

    def nested(self, node: ast.Assign, name: str, call: ast.Call) -> list[ast.stmt]:
        params = self.left(node, name, call)
        function = call.args[0]
        if isinstance(function, ast.Attribute):
            function.value = self.kept.value(function.value)
        bound, keywords = self.kept.arguments(call.args[1:], call.keywords)
        given = [loaded(p.arg, node) for p in params.args]
        named_given = [placed(ast.keyword(p.arg, loaded(p.arg, node)), node) for p in params.kwonlyargs]
        made = placed(ast.Call(function, [*bound, *given], [*keywords, *named_given]), call)
        definition = self.definition(name, params, call.args[0], made)
        write_as(placed(definition, node), node)
        return [*self.kept.taken(), definition]

    def definition(self, name: str, params: ast.arguments, function: ast.expr, made: ast.Call) -> Function:
        if not isinstance(self.function_of(function)[0], ast.AsyncFunctionDef):
            body: list[ast.stmt] = [placed(ast.Return(made), made)]
            return ast.FunctionDef(name, params, body, [], None, None, type_params=[])
        body = [placed(ast.Return(placed(ast.Await(made), made)), made)]
        return ast.AsyncFunctionDef(name, params, body, [], None, None, type_params=[])

    def left(self, node: ast.Assign, name: str, call: ast.Call) -> ast.arguments:
        found = self.target(call.args[0])
        if found is None:
            return self.unknown(node, name, call)
        args, defaults = found
        given = {kw.arg for kw in call.keywords}
        filled = [None] * (len(args) - len(defaults)) + list(defaults)
        rest = list(zip(args, filled, strict=True))[len(call.args) - 1 :]
        at = next((i for i, (arg, _) in enumerate(rest) if arg.arg in given), len(rest))
        later = [(arg, default) for arg, default in rest[at:] if arg.arg not in given]
        first = [default for _, default in rest[:at] if default is not None]
        made = ast.arguments(
            [], [a for a, _ in rest[:at]], None, [a for a, _ in later], [d for _, d in later], None, first
        )
        return relocated(copied(made), node)

    def unknown(self, node: ast.Assign, name: str, call: ast.Call) -> ast.arguments:
        calls = [c for c in own_nodes(self.around[-1]) if isinstance(c, ast.Call) and named(c.func, (name,))]
        counts = {len(c.args) for c in calls}
        if counts <= {0} and not any(c.keywords for c in calls):
            return ast.arguments([], [], None, [], [], None, [])
        text = "`partial` of a function of a library makes a function without parameters here"
        advice = help_only(f"define it: `def {name}(...)` that returns the call with what it is given")
        if len(counts) != 1 or any(c.keywords for c in calls):
            raise error_at(call, Code.UNSUPPORTED_SYNTAX, text, advice)
        taken = {*bound_in(self.around[-1])[0], *(n.id for n in walk(call) if isinstance(n, ast.Name))}
        params = [untaken("value", taken) for _ in range(counts.pop())]
        made = tree_text(partial_call(call, params))
        written = f"def {name}({', '.join(params)}):\n{' ' * node.col_offset}    return {made}"
        fix = Fix(f"define `{name}` with `def`", Applicability.UNSAFE, (replaced(node, written),))
        raise error_at(call, Code.UNSUPPORTED_SYNTAX, text, fix)


def nest_partials(tree: ast.Module, errors: Diagnostics) -> None:
    if not imports_module(tree, MODULE):
        return
    unfold_imports(tree, MODULE, (PARTIAL,), errors)
    Partials(tree, errors).visit(tree)
