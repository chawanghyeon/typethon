import ast

from typethon.syntax.annotation_parts import annotated_parts
from typethon.syntax.astutil import unquoted

INOUT = "inout"
OWN = "own"
MODES = (OWN, INOUT)


def contract_of(ann: ast.expr) -> tuple[str | None, ast.expr]:
    if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id in MODES:
        return ann.value.id, ann.slice
    return None, ann


def mode_of(ann: ast.expr) -> str | None:
    return contract_of(ann)[0]


def written_contract(ann: ast.expr) -> tuple[str | None, ast.expr]:
    return contract_of(unquoted(annotated_parts(ann)[0]))
