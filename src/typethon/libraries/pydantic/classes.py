import ast
from collections.abc import Collection, Container
from keyword import iskeyword

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    Edit,
    Fix,
    Span,
    error_at,
    help_only,
    replaced,
    written_before,
)
from typethon.libraries.pydantic.email_tables import NAME_EMAIL
from typethon.libraries.pydantic.fields import DATACLASS_MODEL, FieldDecl, ModelDecl
from typethon.libraries.pydantic.url_types import base_of
from typethon.syntax.astutil import stands_for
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


def reads_in(annotation: ast.expr) -> list[tuple[ast.Name, bool]]:
    parts = names_within(stands_for(annotation))
    return [(name, name is part) for part in parts for name in names_within(stands_for(part))]


def shadowed(decl: ModelDecl) -> list[tuple[ast.Name, bool]]:
    bound: set[str] = set()
    found: list[tuple[ast.Name, bool]] = []
    for item in decl.node.body:
        if isinstance(item, ast.AnnAssign) and item.value is not None:
            bound.add(field_name(item))
        found += [read for ann in body_annotations(item) for read in reads_in(ann) if read[0].id in bound]
    return found


def named_apart(decl: ModelDecl, name: str, parts: list[tuple[ast.Name, bool]], taken: Container[str]) -> Fix:
    apart = f"{decl.name}{name[:1].upper()}{name[1:]}"
    if apart in taken or vars(decl.node).get(DATACLASS_MODEL) or not all(plain for _, plain in parts):
        return help_only("give the type another name before the class, or give the field an `alias`")
    edits = [written_before(decl.node, f"{apart} = {name}\n\n\n"), *(replaced(part, apart) for part, _ in parts)]
    return Fix(f"write `{apart} = {name}` before the class", Applicability.UNSAFE, tuple(edits))


def check_shadowed(decl: ModelDecl, taken: Container[str]) -> None:
    found = shadowed(decl)
    if not found:
        return
    first = found[0][0]
    message = (
        f"the class sets `{first.id}` to the default of its field, so CPython reads that value here and not the type"
    )
    parts = [read for read in found if read[0].id == first.id]
    raise error_at(first, Code.INVALID_CLASS_DEFINITION, message, named_apart(decl, first.id, parts, taken))


def without_schema(decl: ModelDecl, name: str) -> tuple[str, Fix]:
    if name == "UploadFile":
        message = "a model that a form fills holds no `UploadFile` yet"
        return message, help_only("take the file and each field as parameters of the route, the fields with `Form()`")
    message = (
        f"`{name}` is a class pydantic has no schema for, so `{decl.name}` needs "
        "`arbitrary_types_allowed=True` to hold it"
    )
    return message, help_only("add it to `model_config`")


def check_types(decl: ModelDecl, plain: set[str], taken: Container[str]) -> None:
    check_shadowed(decl, taken)
    if decl.config.arbitrary_types_allowed or not plain:
        return
    for f in decl.fields:
        for part in walk(f.annotation):
            if named(part, plain):
                raise error_at(f.node, Code.INVALID_CLASS_DEFINITION, *without_schema(decl, part.id))


def keyed_field(decl: ModelDecl, kw: ast.keyword) -> FieldDecl:
    key = kw.arg
    for f in decl.fields:
        if f.takes_key(key, decl.config.populate_by_name):
            return f
        if f.name == key:
            span = Span(kw.lineno, kw.col_offset, kw.lineno, kw.col_offset + len(f.name))
            fix = Fix(f"write `{f.alias}=`", Applicability.UNSAFE, (Edit(span, str(f.alias)),))
            if not str(f.alias).isidentifier() or iskeyword(str(f.alias)):
                fix = help_only(
                    f"no keyword can be named `{f.alias}`: write `populate_by_name=True` in its `model_config`"
                )
            message = f"`{f.name}` is set by its alias `{f.alias}`, as `populate_by_name` is off in `{decl.name}`"
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, message, fix)
    message = f"`{decl.name}` has no field `{key}`; pydantic would ignore the argument"
    raise error_at(kw.value, Code.INVALID_ARGUMENTS, message, help_only("remove it"))
