import ast
from collections.abc import Collection

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Edit, Fix, Span, error_at, help_only
from typethon.middle.types import NAME_EMAIL
from typethon.middle.url_types import base_of
from typethon.models.fields import FieldDecl, ModelDecl
from typethon.models.source import field_lines
from typethon.syntax.astutil import named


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


def check_arbitrary(decl: ModelDecl, plain: set[str]) -> None:
    if decl.config.arbitrary_types_allowed or not plain:
        return
    for f in decl.fields:
        for part in ast.walk(f.annotation):
            if named(part, plain):
                message = (
                    f"`{part.id}` is a class pydantic has no schema for, so `{decl.name}` needs "
                    "`arbitrary_types_allowed=True` to hold it"
                )
                raise error_at(f.node, Code.INVALID_CLASS_DEFINITION, message, help_only("add it to `model_config`"))


def named_in_errors(decl: ModelDecl, f: FieldDecl, kw: ast.keyword) -> None:
    if kw.arg in f.choices and kw.arg != f.alias and (decl.model_validators or field_lines(decl, f, 0)):
        message = f"`{f.name}` is checked, and pydantic names the key given in its error; write `{f.alias}=`"
        raise error_at(kw.value, Code.INVALID_ARGUMENTS, message)


def keyed_field(decl: ModelDecl, kw: ast.keyword) -> FieldDecl:
    key = kw.arg
    for f in decl.fields:
        if f.takes_key(key, decl.config.populate_by_name):
            named_in_errors(decl, f, kw)
            return f
        if f.name == key:
            span = Span(kw.lineno, kw.col_offset, kw.lineno, kw.col_offset + len(f.name))
            fix = Fix(f"write `{f.alias}=`", Applicability.UNSAFE, (Edit(span, str(f.alias)),))
            message = f"`{f.name}` is set by its alias `{f.alias}`, as `populate_by_name` is off in `{decl.name}`"
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, message, fix)
    message = f"`{decl.name}` has no field `{key}`; pydantic would ignore the argument"
    raise error_at(kw.value, Code.INVALID_ARGUMENTS, message, help_only("remove it"))
