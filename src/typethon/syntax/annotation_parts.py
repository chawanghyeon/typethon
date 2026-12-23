import ast

from typethon.syntax.astutil import is_moded, is_none, tree_text, union_parts, unquoted


def last_name(node: ast.expr | None) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else None


def name_of(node: ast.expr) -> str:
    return last_name(node) or ""


def subscript_args(node: ast.Subscript) -> list[ast.expr]:
    inner = node.slice
    return list(inner.elts) if isinstance(inner, ast.Tuple) else [inner]


def unannotated(ann: ast.expr | None) -> ast.expr | None:
    while isinstance(ann, ast.Subscript) and name_of(ann.value) == "Annotated":
        ann = subscript_args(ann)[0]
    return ann


def held_type(ann: ast.expr) -> ast.expr:
    plain = unannotated(unquoted(ann)) or ann
    return unquoted(plain.slice) if is_moded(plain) else plain


def annotation_members(ann: ast.expr | None) -> list[ast.expr]:
    ann = unannotated(ann)
    parts = union_parts(ann) if isinstance(ann, ast.BinOp) else None
    if parts is not None:
        return [member for part in parts for member in annotation_members(part)]
    if isinstance(ann, ast.Subscript) and name_of(ann.value) in ("Optional", "Union"):
        return [member for arg in subscript_args(ann) for member in annotation_members(arg)]
    return [] if ann is None else [ann]


def present_members(ann: ast.expr | None) -> list[ast.expr]:
    return [m for m in annotation_members(ann) if not is_none(m)]


def written_members(ann: ast.expr | None) -> tuple[str, ...]:
    return tuple(tree_text(m) for m in present_members(ann))
