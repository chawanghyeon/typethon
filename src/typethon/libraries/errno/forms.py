import ast
import errno

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.library import internal_name
from typethon.middle.natives import built
from typethon.syntax.astutil import anchor_of
from typethon.syntax.import_forms import reads_member, rewrites_module
from typethon.syntax.new_nodes import loaded
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer

MODULE = "errno"
ERRORCODE = "errorcode"
TABLE = internal_name(MODULE, ERRORCODE)
TABLE_SOURCE = f"{TABLE}: dict[int, str] = {dict(errno.errorcode)!r}\n"


class ErrorcodeReads(Transformer):
    def __init__(self) -> None:
        self.found = False

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if reads_member(node, MODULE, ERRORCODE):
            self.found = True
            return loaded(TABLE, node)
        self.generic_visit(node)
        return node


def lower_errorcode(tree: ast.Module, errors: Diagnostics) -> None:
    reads = ErrorcodeReads()
    if not rewrites_module(tree, MODULE, (ERRORCODE,), reads, errors) or not reads.found:
        return
    errors.shown[TABLE] = f"{MODULE}.{ERRORCODE}"
    at = after_imports(tree.body)
    tree.body[at:at] = built(TABLE_SOURCE, anchor_of(tree.body))
