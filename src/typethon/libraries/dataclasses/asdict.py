import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at
from typethon.middle.natives import PREFIX
from typethon.syntax.astutil import placed
from typethon.syntax.calls import visit_arguments
from typethon.syntax.imports import Imported, drop_imports, imports_in
from typethon.syntax.new_nodes import called
from typethon.syntax.walk import Transformer

ASDICT_FLAGS = 49
HIDDEN = f"{PREFIX}dataclass_"


def from_dataclasses(i: Imported, names: Container[str]) -> bool:
    return i.absolute and not i.whole and i.module == "dataclasses" and i.name in names


def is_asdict(e: ast.expr) -> bool:
    return isinstance(e, ast.Name) and e.id == "asdict"


class AsdictCalls(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors
        self.count = 0

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if not is_asdict(node.func):
            self.generic_visit(node)
            return node
        visit_arguments(self, node)
        if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
            message = "`asdict` takes one dataclass object, and no `dict_factory`"
            with self.errors.within():
                raise error_at(node, Code.INVALID_ARGUMENTS, message)
            return node
        self.count += 1
        flags = [placed(ast.Constant(ASDICT_FLAGS), node), placed(ast.Constant(-1), node)]
        return called("$json_held", [called(f"{HIDDEN}asdict", [node.args[0], *flags], node)], node)

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if is_asdict(node) and isinstance(node.ctx, ast.Load):
            with self.errors.within():
                raise error_at(node, Code.UNSUPPORTED_SYNTAX, "`asdict` is called, as `asdict(obj)`, not passed on")
        return node


def lower_asdict(tree: ast.Module, errors: Diagnostics) -> bool:
    given = [i for i in imports_in(tree) if from_dataclasses(i, ("asdict",))]
    plain = [i.statement for i in given if not i.aliased]
    if not plain:
        return False
    drop_imports(tree, lambda i: i in given and i.statement in plain)
    calls = AsdictCalls(errors)
    calls.visit(tree)
    return calls.count > 0
