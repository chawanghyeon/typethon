import ast
from collections.abc import Collection

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Edit, Fix, Span, error_at, help_only
from typethon.libraries.pydantic.email_tables import NAME_EMAIL
from typethon.libraries.pydantic.fields import FieldDecl, ModelDecl
from typethon.libraries.pydantic.url_types import base_of
from typethon.syntax.declarations import field_name
from typethon.syntax.expressions import named
from typethon.syntax.names import names_within
from typethon.syntax.scopes import own_parameters
from typethon.syntax.walk import walk


def plain_classes(tree: ast.Module, models: Collection[str]) -> set[str]:
    found: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or node.name in models or node.decorator_list or node.keywords:
            continue
        if node.name == NAME_EMAIL.name:
            continue
        if base_of(node.name) is None and all(named(b, {"object", *found}) for b in node.bases):
            found.add(node.name)
    return found


def body_annotations(item: ast.stmt) -> list[ast.expr]:
    if isinstance(item, ast.AnnAssign):
        return [item.annotation]
    if not isinstance(item, ast.FunctionDef):
        return []
    given = [*(arg.annotation for arg in own_parameters(item.args)), item.returns]
    return [annotation for annotation in given if annotation is not None]


def check_shadowed(decl: ModelDecl) -> None:
    bound: set[str] = set()
    for item in decl.node.body:
        if isinstance(item, ast.AnnAssign) and item.value is not None:
            bound.add(field_name(item))
        for annotation in body_annotations(item):
            for part in names_within(annotation):
                if part.id in bound:
                    raise error_at(
                        part,
                        Code.INVALID_CLASS_DEFINITION,
                        f"the class sets `{part.id}` to the default of its field, so CPython reads that value here "
                        "and not the type",
                        help_only("give the type another name before the class, or give the field an `alias`"),
                    )


def check_types(decl: ModelDecl, plain: set[str]) -> None:
    check_shadowed(decl)
    if decl.config.arbitrary_types_allowed or not plain:
        return
    for f in decl.fields:
        for part in walk(f.annotation):
            if named(part, plain):
                message = (
                    f"`{part.id}` is a class pydantic has no schema for, so `{decl.name}` needs "
                    "`arbitrary_types_allowed=True` to hold it"
                )
                raise error_at(f.node, Code.INVALID_CLASS_DEFINITION, message, help_only("add it to `model_config`"))


def keyed_field(decl: ModelDecl, kw: ast.keyword) -> FieldDecl:
    key = kw.arg
    for f in decl.fields:
        if f.takes_key(key, decl.config.populate_by_name):
            return f
        if f.name == key:
            span = Span(kw.lineno, kw.col_offset, kw.lineno, kw.col_offset + len(f.name))
            fix = Fix(f"write `{f.alias}=`", Applicability.UNSAFE, (Edit(span, str(f.alias)),))
            message = f"`{f.name}` is set by its alias `{f.alias}`, as `populate_by_name` is off in `{decl.name}`"
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, message, fix)
    message = f"`{decl.name}` has no field `{key}`; pydantic would ignore the argument"
    raise error_at(kw.value, Code.INVALID_ARGUMENTS, message, help_only("remove it"))
