import ast

from typethon.middle.library import Forms, Library, defined_in
from typethon.syntax.expressions import is_literal, string_literal
from typethon.syntax.new_nodes import lambda_of
from typethon.syntax.walk import copied

MODULE = "operator"
ITEM = "itemgetter"
GETTERS = {
    ITEM: "as a call such as `key=itemgetter(1)`, which becomes a lambda",
    "attrgetter": "as a call such as `key=attrgetter('x')`, which becomes a lambda",
}


def getter_part(arg: ast.expr, item: ast.Name, name: str) -> ast.expr | None:
    base = copied(item)
    if name == ITEM:
        return ast.Subscript(base, copied(arg), ast.Load()) if is_literal(arg) else None
    names = (string_literal(arg) or "").split(".")
    if not all(n.isidentifier() for n in names):
        return None
    out: ast.expr = base
    for attr in names:
        out = ast.Attribute(out, attr, ast.Load())
    return out


def getter_lambda(node: ast.Call, name: str, param: str) -> ast.Lambda | None:
    item = ast.Name(param, ast.Load())
    parts = [getter_part(arg, item, name) for arg in node.args]
    if not parts or node.keywords or None in parts:
        return None
    found = [p for p in parts if p is not None]
    return lambda_of(node, [param], found[0] if len(found) == 1 else ast.Tuple(found, ast.Load()))


class OperatorForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name not in GETTERS:
            return None
        made = getter_lambda(node, name, self.program.internal((MODULE, "item")))
        if made is None:
            text = f"`{name}` takes literal {'item numbers or keys' if name == ITEM else 'attribute names'}"
            return self.program.refused(node, text)
        return made


LIBRARY = Library(MODULE, sources=defined_in(MODULE), only_as=GETTERS, forms=OperatorForms)
