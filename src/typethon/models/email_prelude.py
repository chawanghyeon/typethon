import ast

from typethon.middle.natives import Native, built
from typethon.middle.types import INT, STR
from typethon.models.rewrite import insert_at
from typethon.syntax.astutil import taken_names

MODULES = ("pydantic", "pydantic.networks")
NAMES = ("EmailStr", "NameEmail")
NATIVES = {"email_part": (Native((STR, INT), STR, "tt_email_part"),)}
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
        tree.body[start:start] = built(NAME_EMAIL_SOURCE, tree.body[min(start, len(tree.body) - 1)])
    return bool(found)
