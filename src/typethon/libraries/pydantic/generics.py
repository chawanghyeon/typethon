import ast
from collections.abc import Container
from dataclasses import replace

from typethon.libraries.pydantic.fields import FieldDecl, ModelDecl
from typethon.syntax.annotation_parts import generic_params, named_base, subscripts
from typethon.syntax.expressions import named
from typethon.syntax.statements import assigned_target
from typethon.syntax.walk import Transformer, copied, walk


def type_variable_call(node: ast.stmt) -> ast.Call | None:
    if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and named(node.value.func, ("TypeVar",)):
        return node.value
    return None


def type_variables(tree: ast.Module) -> set[str]:
    found: set[str] = set()
    for node in tree.body:
        target = assigned_target(node) if isinstance(node, ast.Assign) else None
        if isinstance(target, ast.Name) and type_variable_call(node) is not None:
            found.add(target.id)
    return found


def open_bounds(tree: ast.Module, roots: Container[str]) -> None:
    for node in tree.body:
        call = type_variable_call(node)
        if call is not None:
            call.keywords = [kw for kw in call.keywords if not (kw.arg == "bound" and named(kw.value, roots))]


def generic_names(node: ast.ClassDef, variables: Container[str]) -> tuple[str, ...]:
    declared = tuple(p.id for b in node.bases for p in generic_params(b) or [] if isinstance(p, ast.Name))
    if declared:
        return declared
    given = (n.id for b in node.bases if isinstance(b, ast.Subscript) for n in walk(b.slice) if isinstance(n, ast.Name))
    return tuple(dict.fromkeys(n for n in given if n in variables))


class Substitute(Transformer):
    def __init__(self, given: dict[str, ast.expr]) -> None:
        self.given = given

    def visit_Name(self, node: ast.Name) -> ast.expr:
        found = self.given.get(node.id)
        return node if found is None else copied(found)


def inherited_fields(parent: ModelDecl | None, base: ast.expr) -> list[FieldDecl]:
    if parent is None:
        return []
    if not parent.type_vars or not isinstance(base, ast.Subscript):
        return list(parent.fields)
    given = dict(zip(parent.type_vars, subscripts(base), strict=False))
    return [replace(f, annotation=Substitute(given).visit(copied(f.annotation))) for f in parent.fields]


def model_bases(bases: list[ast.expr], roots: Container[str]) -> list[ast.expr]:
    kept = [b for b in bases if generic_params(b) is not None or (named_base(b) or "") not in roots]
    parametrized: list[ast.expr] = [b for b in kept if isinstance(b, ast.Subscript) and generic_params(b) is None]
    return parametrized or kept
