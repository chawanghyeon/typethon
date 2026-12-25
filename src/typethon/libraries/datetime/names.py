import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.datetime.table import CONSTANTS, OWN
from typethon.libraries.datetime.type import TZINFO
from typethon.syntax.astutil import placed, write_as
from typethon.syntax.import_forms import reads_module, whole_names
from typethon.syntax.imports import imports_in
from typethon.syntax.scopes import names_module
from typethon.syntax.walk import Transformer

EXPORTS = frozenset((*OWN, TZINFO.name, "UTC"))
MODULE_PREFIX = "datetime."


def class_of(name: str, imported: frozenset[str]) -> str | None:
    base = name.removeprefix(MODULE_PREFIX)
    return base if base in OWN and (name != base or base in imported) else None


class Rewriter(Transformer):
    def __init__(self, module: bool, imported: frozenset[str]) -> None:
        self.module = module
        self.imported = imported

    def named(self, node: ast.expr) -> str | None:
        return class_of(node.id, self.imported) if isinstance(node, ast.Name) else None

    def static_call(self, owner: str, attr: str, node: ast.AST) -> ast.Call:
        func = placed(ast.Attribute(placed(ast.Name(owner, ast.Load()), node), attr, ast.Load()), node)
        call = placed(ast.Call(func, [], []), node)
        write_as(call, node)
        return call

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id == "UTC" and "UTC" in self.imported and isinstance(node.ctx, ast.Load):
            return self.static_call(f"{MODULE_PREFIX}timezone", "utc", node)
        return node

    def is_module(self, value: ast.expr) -> bool:
        return reads_module(value, "datetime") and ("datetime" not in self.imported or names_module(value))

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        value = node.value
        if self.module and self.is_module(value) and node.attr in EXPORTS:
            if node.attr == "UTC":
                return self.static_call(f"{MODULE_PREFIX}timezone", "utc", node)
            return placed(ast.Name(f"{MODULE_PREFIX}{node.attr}", node.ctx), node)
        owner = self.named(value)
        if owner is not None and (owner, node.attr) in CONSTANTS and isinstance(node.ctx, ast.Load):
            return self.static_call(value.id if isinstance(value, ast.Name) else owner, node.attr, node)
        return node


def settle(tree: ast.Module, module: bool, imported: frozenset[str]) -> None:
    if "datetime" in imported and "datetime" in whole_names(tree):
        raise error_at(
            next(i.statement for i in imports_in(tree) if not i.whole and i.name == "datetime"),
            Code.NAME_CONFLICT,
            "`datetime` is both the module and the class here, and `datetime.datetime` cannot tell them apart",
            help_only("import only the module and write `datetime.datetime`, or import only the classes"),
        )
    if module or imported:
        Rewriter(module, imported).visit(tree)
        ast.fix_missing_locations(tree)
