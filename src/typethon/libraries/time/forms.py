import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.libraries.time.source import written
from typethon.middle.natives import built
from typethon.syntax.astutil import anchor_of
from typethon.syntax.import_forms import reads_member, reads_module, rewrites_module
from typethon.syntax.new_nodes import called, loaded
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer

MODULE = "time"
PREFIX = "_time_"
STRUCT = "struct_time"
FORMATS = "strftime"
MEMBERS = ("asctime", "ctime", "gmtime", "localtime", "mktime", "strptime", STRUCT)
SHOWN = {f"{PREFIX}{name}": f"{MODULE}.{name}" for name in (*MEMBERS, FORMATS)}
TAKES_FIELDS = {"asctime": 0, "mktime": 0, FORMATS: 1}
FIELDS = 9


class TimeForms(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors
        self.used = False

    def named(self, name: str, node: ast.AST) -> ast.expr:
        self.used = True
        return loaded(f"{PREFIX}{name}", node)

    def fields(self, given: ast.expr) -> ast.expr:
        if not isinstance(given, ast.Tuple):
            return given
        if len(given.elts) != FIELDS or any(isinstance(e, ast.Starred) for e in given.elts):
            message = "a time written as a tuple has nine ints, from the year to `tm_isdst`"
            self.errors.unsupported(given, message, "write `time.struct_time((...))` with the nine of them")
            return given
        self.used = True
        return called(f"{PREFIX}{STRUCT}", [given], given)

    def visit_Call(self, node: ast.Call) -> ast.Call:
        func = node.func
        place = TAKES_FIELDS.get(func.attr) if isinstance(func, ast.Attribute) else None
        if place is not None and isinstance(func, ast.Attribute) and reads_module(func.value, MODULE):
            if len(node.args) > place:
                node.args[place] = self.fields(node.args[place])
            if func.attr == FORMATS and len(node.args) + len(node.keywords) > 1:
                node.func = self.named(FORMATS, func)
        self.generic_visit(node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if any(reads_member(node, MODULE, name) for name in MEMBERS):
            return self.named(node.attr, node)
        self.generic_visit(node)
        return node


def lower_time(tree: ast.Module, errors: Diagnostics) -> None:
    forms = TimeForms(errors)
    if not rewrites_module(tree, MODULE, (*MEMBERS, FORMATS), forms, errors) or not forms.used:
        return
    errors.shown |= SHOWN
    at = after_imports(tree.body)
    tree.body[at:at] = built(written(), anchor_of(tree.body))
