import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.os.environment import ENVIRON_READ_ONLY, ENVIRON_WRITES
from typethon.middle.library import Lowering, member_call
from typethon.syntax.astutil import placed
from typethon.syntax.import_forms import member_path
from typethon.syntax.new_nodes import membership
from typethon.syntax.walk import Transformer, copied

ENVIRON = "os.environ"


class OsNames(Transformer):
    def __init__(self, executable: bool) -> None:
        self.executable = executable

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        path = member_path(node.func)
        if path == f"{ENVIRON}.get" and isinstance(node.func, ast.Attribute):
            node.func.attr = "$get"
        if path != "os.path.join" or len(node.args) < 3 or node.keywords:
            return node
        joined = node.args[0]
        for part in node.args[1:]:
            joined = placed(ast.Call(copied(node.func), [joined, part], []), node)
        return joined

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        self.generic_visit(node)
        if member_path(node.value) != ENVIRON:
            return node
        if not isinstance(node.ctx, ast.Load):
            reason, advice = ENVIRON_WRITES if self.executable else ENVIRON_READ_ONLY
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, reason, help_only(advice))
        return member_call(node.value, "$item", [node.slice], node)

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        self.generic_visit(node)
        op = node.ops[0]
        if len(node.ops) != 1 or not isinstance(op, ast.In | ast.NotIn) or member_path(node.comparators[0]) != ENVIRON:
            return node
        return membership(op, member_call(node.comparators[0], "$has", [node.left], node), node)


def lower(given: Lowering) -> OsNames:
    return OsNames(given.executable)
