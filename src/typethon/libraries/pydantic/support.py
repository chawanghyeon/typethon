import ast

from typethon.libraries.pydantic.fields import ModelDecl, ModelKind
from typethon.libraries.pydantic.source import (
    helper_functions,
    support,
)
from typethon.libraries.pydantic.type_adapters import Adapter
from typethon.syntax.astutil import relocated, shared_at
from typethon.syntax.declarations import classes_in
from typethon.syntax.imports import drop_empty_imports
from typethon.syntax.made_names import parsed
from typethon.syntax.statements import insert_at, insert_located
from typethon.syntax.walk import walk

SUPPORT_IMPORTS = (
    ("dataclasses", "dataclass"),
    ("typethon", "inout"),
    ("typethon", "own"),
    ("typethon", "borrow"),
    ("typing", "Literal"),
    ("typing", "Self"),
)
SECRET_STR = """
class SecretStr:
    def __init__(self, secret_value: str) -> None:
        self.ttw__secret_value: str = secret_value

    def get_secret_value(self) -> str:
        return self.ttw__secret_value

    def __len__(self) -> int:
        return len(self.ttw__secret_value)

    def __str__(self) -> str:
        return "**********" if len(self.ttw__secret_value) > 0 else ""

    def __repr__(self) -> str:
        return "SecretStr('**********')" if len(self.ttw__secret_value) > 0 else "SecretStr('')"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SecretStr) and self.ttw__secret_value == other.ttw__secret_value
"""
VALIDATION_ERROR = "class ValidationError(ValueError):\n    pass"


def support_anchor(
    tree: ast.Module, decls: dict[str, ModelDecl], adapters: dict[str, Adapter], named: bool
) -> ast.stmt | None:
    held = [*classes_in(tree.body, decls), *(a.node for a in adapters.values())]
    return next(iter(held or (tree.body[insert_at(tree) :] if named else [])), None)


def add_support(tree: ast.Module, first: ast.stmt, used: set[str], kinds: list[ModelKind]) -> None:
    at, anchor = tree.body.index(first), shared_at(first)
    made = [] if classes_in(tree.body, ("ValidationError",)) else ast.parse(VALIDATION_ERROR).body
    tree.body[at:at] = [relocated(n, anchor) for n in [*made, *helper_functions(anchor)]]
    imports: list[ast.stmt] = [ast.ImportFrom(module, [ast.alias(name)], 0) for module, name in SUPPORT_IMPORTS]
    if "model_copy" in used:
        imports.append(ast.Import([ast.alias("copy")]))
    for kind in kinds:
        tree.body[at:at] = support(kind.support, anchor)
        imports += [ast.Import([ast.alias(name)]) for name in kind.imports]
    start = insert_at(tree)
    insert_located(tree, start, imports, shared_at(tree.body[start]))


def add_secret(tree: ast.Module) -> None:
    start = insert_at(tree)
    if start < len(tree.body):
        insert_located(tree, start, parsed(SECRET_STR).body, shared_at(tree.body[start]))


def drop_annotated(tree: ast.Module) -> None:
    if any(isinstance(n, ast.Name) and n.id == "Annotated" for n in walk(tree)):
        return
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "typing":
            node.names = [a for a in node.names if a.name != "Annotated"]
    drop_empty_imports(tree)
