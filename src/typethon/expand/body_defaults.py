import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.syntax.astutil import placed
from typethon.syntax.statements import assigned_name, assigned_value
from typethon.syntax.walk import Transformer, copied, walk
from typethon.validate.class_shape import attribute_wrapper

WRITTEN_OUT = (
    ast.Constant,
    ast.UnaryOp,
    ast.BinOp,
    ast.Tuple,
    ast.Name,
    ast.Attribute,
    ast.operator,
    ast.unaryop,
    ast.Load,
)


class BodyNames(Transformer):
    def __init__(self) -> None:
        self.known: dict[str, ast.expr | None] = {}

    def visit_Lambda(self, node: ast.Lambda) -> ast.Lambda:
        node.args = self.visit(node.args)
        return node

    def comprehension(self, node: ast.ListComp | ast.SetComp | ast.GeneratorExp | ast.DictComp) -> ast.expr:
        node.generators[0].iter = self.visit(node.generators[0].iter)
        return node

    visit_ListComp = comprehension
    visit_SetComp = comprehension
    visit_GeneratorExp = comprehension
    visit_DictComp = comprehension

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id not in self.known:
            return node
        value = self.known[node.id]
        if value is None:
            message = f"the default reads `{node.id}`, which the class body works out above it"
            advice = help_only(f"give `{node.id}` its value in the module, above the class")
            raise error_at(node, Code.INVALID_CONSTANT, message, advice)
        return placed(copied(value), node)

    def note(self, name: str, value: ast.expr) -> None:
        parts = list(walk(value))
        simple = all(isinstance(part, WRITTEN_OUT) for part in parts)
        worked = any(isinstance(part, ast.Name) and self.known.get(part.id, part) is None for part in parts)
        self.known[name] = self.visit(copied(value)) if simple and not worked else None


def write_body_defaults(tree: ast.Module, errors: Diagnostics) -> None:
    for node in [node for node in walk(tree) if isinstance(node, ast.ClassDef)]:
        names = BodyNames()
        for item in node.body:
            name, value = assigned_name(item), assigned_value(item)
            if name is None or value is None:
                continue
            if isinstance(item, ast.AnnAssign) and attribute_wrapper(item.annotation) is None:
                with errors.within():
                    item.value = value = names.visit(value)
            names.note(name, value)
