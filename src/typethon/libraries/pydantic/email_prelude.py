import ast

from typethon.libraries.pydantic.email_tables import EMAIL_CHECK
from typethon.middle.natives import Native, built
from typethon.middle.types import INT, STR
from typethon.syntax.astutil import anchor_of
from typethon.syntax.imports import taken_names
from typethon.syntax.statements import insert_at

MODULES = ("pydantic", "pydantic.networks")
NAMES = ("EmailStr", "NameEmail")
NATIVES = {"email_part": (Native((STR, INT), STR, "tt_email_part", (EMAIL_CHECK,)),)}
NAME_EMAIL_SOURCE = """
class NameEmail:
    def __init__(self, name: str, email: str) -> None:
        self.name: str = name
        self.email: str = email

    def __str__(self) -> str:
        if "@" in self.name:
            return '"' + self.name + '" <' + self.email + ">"
        return self.name + " <" + self.email + ">"

    def __repr__(self) -> str:
        return "NameEmail(name=" + repr(self.name) + ", email=" + repr(self.email) + ")"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, NameEmail) and self.name == other.name and self.email == other.email
"""


def take_names(tree: ast.Module) -> set[str]:
    return taken_names(tree, MODULES, NAMES)


def lower_emails(tree: ast.Module) -> bool:
    found = take_names(tree)
    if "NameEmail" in found and tree.body:
        start = insert_at(tree)
        tree.body[start:start] = built(NAME_EMAIL_SOURCE, anchor_of(tree.body[start:] or tree.body[-1:]))
    return bool(found)
