import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.libraries.pydantic.types import nullable_member, replaced
from typethon.syntax.annotation_parts import (
    TOLD_BY,
    annotated_layer,
    annotation_members,
    generic_name,
    is_annotated,
    unquoted,
)
from typethon.syntax.calls import called_name, sole_argument
from typethon.syntax.contracts import CONTRACTS
from typethon.syntax.expressions import string_literal
from typethon.syntax.statements import assigned_name
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import Transformer, copied, walk

LAYERS = (*CONTRACTS, "Optional", "Union")
HOLDERS = ("list", "List", "dict", "Dict", "tuple", "Tuple", "Sequence", "Iterable", "Mapping")


def told_apart(e: ast.expr) -> tuple[ast.expr, str] | None:
    if not is_annotated(e):
        return None
    held, metadata = annotated_layer(e)
    call = metadata[0] if len(metadata) == 1 else None
    if not isinstance(call, ast.Call) or called_name(call) != "Field" or call.args or len(call.keywords) != 1:
        return None
    key = string_literal(call.keywords[0].value) if call.keywords[0].arg == "discriminator" else None
    return None if key is None or len(annotation_members(held)) < 2 else (held, key)


class Marked(Transformer):
    def item(self, e: ast.expr) -> ast.expr:
        e = unquoted(e)
        member = nullable_member(e)
        found = told_apart(e if member is None else member)
        if found is None:
            return self.visit(e)
        held = copied(found[0])
        made = held if member is None else replaced(e, member, held)
        vars(made)[TOLD_BY] = found[1]
        return made

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        name = generic_name(node)
        if name in HOLDERS and isinstance(node.slice, ast.Tuple):
            node.slice.elts = [self.item(part) for part in node.slice.elts]
        elif name in HOLDERS:
            node.slice = self.item(node.slice)
        elif is_annotated(node) and isinstance(node.slice, ast.Tuple):
            node.slice.elts[0] = self.visit(node.slice.elts[0])
        elif name in LAYERS:
            self.generic_visit(node)
        return node


class Adapters(Transformer):
    def __init__(self, aliases: dict[str, ast.expr]) -> None:
        self.aliases = aliases

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if called_name(node) == "TypeAdapter" and sole_argument(node) is not None:
            node.args = [Marked().item(with_names(copied(node.args[0]), self.aliases))]
        return node


def with_names(e: ast.expr, aliases: dict[str, ast.expr]) -> ast.expr:
    return Replaced(aliases).visit(e)


def mark_tagged(tree: ast.Module, errors: Diagnostics) -> None:
    named_types = ((assigned_name(s), getattr(s, "value", None)) for s in tree.body)
    aliases = {name: value for name, value in named_types if name is not None and is_annotated(value)}
    adapters, marked = Adapters({n: v for n, v in aliases.items() if told_apart(v) is not None}), Marked()
    for stmt in tree.body:
        with errors.within():
            adapters.visit(stmt)
            mark_annotations(stmt, marked)


def mark_annotations(stmt: ast.stmt, marked: Marked) -> None:
    for node in walk(stmt):
        if isinstance(node, ast.arg | ast.AnnAssign) and node.annotation is not None:
            node.annotation = marked.visit(node.annotation)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.returns is not None:
            node.returns = marked.item(node.returns)
