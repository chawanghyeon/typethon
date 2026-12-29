import ast

from typethon.diagnostics.errors import Applicability, Fix, help_only, replaced
from typethon.middle.types import BOOL, FLOAT, INT, STR, EnumT, Type
from typethon.syntax.astutil import source_text
from typethon.typeck.annotations import narrowed_fix
from typethon.typeck.state import FnCtxt


def number_as_text(node: ast.AST, left: Type, right: Type) -> Fix | None:
    if STR not in (left, right) or not {left, right} <= {STR, INT, FLOAT}:
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        number = node.right if left == STR else node.left
    elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add) and left == STR:
        number = node.value
    else:
        return None
    return help_only(f"`+` joins two texts; write the number as one: `str({source_text(number)})`")


def member_value(cx: FnCtxt, left: Type, right: Type, e: ast.Compare) -> Fix | None:
    for side, t, other in ((e.left, left, right), (e.comparators[0], right, left)):
        enum = cx.enums.get(t.name) if isinstance(t, EnumT) and len(e.ops) == 1 else None
        if enum is not None and not enum.data and enum.value_type() == other:
            text = narrowed_fix(side, "{}.value").edits[0].content
            return help_only(f"CPython never finds them equal; compare the value of the member: `{text}`")
    return None


def counted_fix(node: ast.AST, left: Type, right: Type) -> Fix | None:
    if BOOL not in (left, right) or not {left, right} <= {BOOL, INT, FLOAT}:
        return None
    if isinstance(node, ast.BinOp):
        counted = [e for e, t in ((node.left, left), (node.right, right)) if t == BOOL]
    elif isinstance(node, ast.AugAssign) and left != BOOL:
        counted = [node.value]
    else:
        return None
    texts = [f"int({source_text(e)})" for e in counted]
    said = " and ".join(f"`{text}`" for text in texts)
    return Fix(f"count a bool as a number: {said}", Applicability.SAFE, tuple(map(replaced, counted, texts)))
