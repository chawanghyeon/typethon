import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.library import Expansion
from typethon.syntax.astutil import placed
from typethon.syntax.calls import keyword_values
from typethon.syntax.import_forms import reads_member, rewrites_module
from typethon.syntax.walk import Transformer

MODULE = "contextvars"
VARIABLE, TOKEN, CONTEXT = "ContextVar", "Token", "Context"
DEFAULT = "$default"
NAMES = (VARIABLE, TOKEN, CONTEXT, "copy_context")
SHAPE = "`ContextVar` takes a name, and a default as the keyword `default`"
SHAPE_ADVICE = 'write `ContextVar("name")` or `ContextVar("name", default=value)`'
OUTSIDE = (
    "an extension module does not see the context that Python keeps for each task",
    "keep the `ContextVar` in the Python program, and pass its value to the module",
)
SERVED = (
    "FastAPI runs each dependency and handler in a context of its own, which typethon does not keep",
    "keep what belongs to one request in `request.state`",
)


class ContextForms(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        made = node.func.value if isinstance(node.func, ast.Subscript) else node.func
        if not reads_member(made, MODULE, VARIABLE):
            return node
        given = keyword_values(node)
        if len(node.args) != 1 or len(given) != len(node.keywords) or given.keys() - {"default"}:
            self.errors.unsupported(node, SHAPE, SHAPE_ADVICE)
        held = placed(ast.List(list(given.values()), ast.Load()), node)
        node.keywords = [placed(ast.keyword(DEFAULT, held), node)]
        return node


def lower_contextvars(tree: ast.Module, given: Expansion) -> None:
    if rewrites_module(tree, MODULE, NAMES, ContextForms(given.errors), given.errors):
        given.program_only(tree, MODULE, OUTSIDE, SERVED)
