import ast

from typethon.libraries.pydantic.fields import (
    ModelDecl,
)
from typethon.libraries.pydantic.settings import SETTINGS_SUPPORT
from typethon.libraries.pydantic.source import (
    helper_functions,
    support,
)
from typethon.libraries.pydantic.type_adapters import Adapter
from typethon.syntax.astutil import (
    classes_in,
    drop_empty_imports,
    insert_at,
    insert_located,
    relocated,
)
from typethon.syntax.walk import walk

SETTINGS_IMPORTS = ("os", "json")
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
        self.secret_value: str = secret_value

    def get_secret_value(self) -> str:
        return self.secret_value

    def __len__(self) -> int:
        return len(self.secret_value)

    def __str__(self) -> str:
        return "**********" if len(self.secret_value) > 0 else ""

    def __repr__(self) -> str:
        return "SecretStr('**********')" if len(self.secret_value) > 0 else "SecretStr('')"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SecretStr) and self.secret_value == other.secret_value
"""
VALIDATION_ERROR = "class ValidationError(ValueError):\n    pass"


def support_anchor(tree: ast.Module, decls: dict[str, ModelDecl], adapters: dict[str, Adapter]) -> ast.stmt | None:
    models = classes_in(tree.body, decls)
    return models[0] if models else next((a.node for a in adapters.values()), None)


def add_support(tree: ast.Module, first: ast.stmt, used: set[str], settings: bool) -> None:
    at = tree.body.index(first)
    made = ast.parse(VALIDATION_ERROR).body
    tree.body[at:at] = [relocated(n, first) for n in [*made, *helper_functions(first)]]
    imports: list[ast.stmt] = [ast.ImportFrom(module, [ast.alias(name)], 0) for module, name in SUPPORT_IMPORTS]
    if "model_copy" in used:
        imports.append(ast.Import([ast.alias("copy")]))
    if settings:
        tree.body[at:at] = support(SETTINGS_SUPPORT, first)
        imports += [ast.Import([ast.alias(name)]) for name in SETTINGS_IMPORTS]
    start = insert_at(tree)
    anchor = tree.body[start] if start < len(tree.body) else first
    insert_located(tree, start, imports, anchor)


def add_secret(tree: ast.Module) -> None:
    start = insert_at(tree)
    if start < len(tree.body):
        insert_located(tree, start, ast.parse(SECRET_STR).body, tree.body[start])


def drop_annotated(tree: ast.Module) -> None:
    if any(isinstance(n, ast.Name) and n.id == "Annotated" for n in walk(tree)):
        return
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "typing":
            node.names = [a for a in node.names if a.name != "Annotated"]
    drop_empty_imports(tree)
