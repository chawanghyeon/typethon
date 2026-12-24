import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.library import Lowering, member_call
from typethon.syntax.calls import sole_argument
from typethon.syntax.expressions import is_none
from typethon.syntax.import_forms import member_path
from typethon.syntax.walk import Transformer

ARGV, EXIT = "sys.argv", "sys.exit"
MUTATORS = ("append", "extend", "insert", "remove", "pop", "clear", "sort", "reverse")
ARGV_COPY = "`sys.argv` is a copy in typethon, so changing it changes nothing"
ARGV_HELP = "copy it into a list of your own first: `args = list(sys.argv)`"


class Arguments(Transformer):
    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        reads = member_path(node) == ARGV and isinstance(node.ctx, ast.Load)
        return member_call(node.value, "$argv", [], node) if reads else node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr in MUTATORS and member_path(f.value) == ARGV:
            raise error_at(f, Code.UNSUPPORTED_SYNTAX, ARGV_COPY, help_only(ARGV_HELP))
        self.generic_visit(node)
        given = sole_argument(node)
        if given is not None and is_none(given) and member_path(f) == EXIT:
            node.args, node.keywords = [], []
        return node

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        if not isinstance(node.ctx, ast.Load) and member_path(node.value) == ARGV:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, ARGV_COPY, help_only(ARGV_HELP))
        self.generic_visit(node)
        return node


def lower(given: Lowering) -> Arguments:
    return Arguments()
