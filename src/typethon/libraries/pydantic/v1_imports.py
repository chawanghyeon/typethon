import ast
from collections.abc import Set
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostics,
    Edit,
    Fix,
    error_at,
    help_only,
    replaced,
    written_after,
)
from typethon.libraries.pydantic.email_prelude import NAMES as MAILBOXES
from typethon.libraries.pydantic.rewrite import SUPPORTED
from typethon.libraries.pydantic.url_types import NAMES as ADDRESSES
from typethon.libraries.pydantic.v1 import V1_NAMES, model_names
from typethon.syntax.annotation_parts import annotation_members, generic_name, unannotated
from typethon.syntax.astutil import tree_text
from typethon.syntax.declarations import annotated_fields, field_name
from typethon.syntax.expressions import is_none, named

MODEL = "BaseModel"


@dataclass(frozen=True)
class Older:
    module: str
    home: str
    names: frozenset[str]
    reason: str


OLDER = (
    Older(
        "pydantic.v1",
        "pydantic",
        frozenset((*SUPPORTED, *V1_NAMES, *MAILBOXES, *ADDRESSES)),
        "it is the pydantic 1 API, which checks and writes models differently from pydantic 2, and typethon follows "
        "pydantic 2",
    ),
    Older(
        "fastapi.temp_pydantic_v1_params",
        "fastapi",
        frozenset(("Body", "Cookie", "File", "Form", "Header", "Path", "Query")),
        "it held the parameters of pydantic 1 models, and FastAPI has taken it out",
    ),
)


def may_be_none(annotation: ast.expr) -> bool:
    held = unannotated(annotation)
    if held is None or named(held, ("Any",)) or generic_name(held) == "Optional":
        return True
    return any(is_none(member) for member in annotation_members(held))


def filled_fields(tree: ast.Module, node: ast.ImportFrom) -> list[Edit]:
    roots = {a.asname or a.name for a in node.names if a.name == MODEL}
    models: Set[str] = model_names(tree, roots).keys()
    file = getattr(node, "file", None)
    classes = [c for c in tree.body if isinstance(c, ast.ClassDef) and c.name in models]
    return [
        written_after(field, " = None")
        for cls in classes
        if getattr(cls, "file", None) == file
        for field in annotated_fields(cls)
        if field.value is None and not field_name(field).startswith("_") and may_be_none(field.annotation)
    ]


def older_import(tree: ast.Module, node: ast.ImportFrom, older: Older) -> CompileError:
    message = f"typethon has no `{node.module}`: {older.reason}"
    lacking = [f"`{older.home}.{a.name}`" for a in node.names if a.name not in older.names]
    if node.module != older.module or lacking:
        listed = ", ".join(lacking) or f"`{node.module}`"
        fix = help_only(f"write this for `{older.home}`; typethon has no {listed} to import in its place")
        return error_at(node, Code.UNRESOLVED_IMPORT, message, fix)
    line = f"from {older.home} import {', '.join(map(tree_text, node.names))}"
    filled = filled_fields(tree, node)
    more = ", and the default `None` that pydantic 1 gives a field that may be `None`" if filled else ""
    fix = Fix(f"write `{line}`{more}", Applicability.UNSAFE, (replaced(node, line), *filled))
    return error_at(node, Code.UNRESOLVED_IMPORT, message, fix)


def refuse_older(tree: ast.Module, errors: Diagnostics) -> None:
    known = len(errors.found)
    for node in tree.body:
        if not isinstance(node, ast.ImportFrom) or node.level:
            continue
        module = f"{node.module}."
        older = next((o for o in OLDER if module.startswith(f"{o.module}.")), None)
        if older is not None:
            with errors.within():
                raise older_import(tree, node, older)
    errors.settle_after(known, tree)
