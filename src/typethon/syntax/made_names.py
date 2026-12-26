import ast
import re
from itertools import count

from typethon.syntax.walk import walk

MADE, MARK = "ttw__", "$"
MARKED = re.compile(r"\$(?=\w)")
RENAMED = ("id", "name", "arg", "attr", "asname")


def made_name(name: str) -> str:
    return MARK + name[len(MADE) :] if name.startswith(MADE) else name


def hidden(name: str) -> bool:
    return name.startswith(MARK)


def stand_in(source: str) -> str:
    return next(name for n in count() if (name := f"ttw{n}__") not in source)


def renamed(node: ast.AST) -> None:
    for attribute in RENAMED:
        value = getattr(node, attribute, None)
        if isinstance(value, str):
            setattr(node, attribute, made_name(value))


def restored(node: ast.AST, stand: str) -> None:
    for attribute in (*RENAMED, "value"):
        value = getattr(node, attribute, None)
        if isinstance(value, str):
            setattr(node, attribute, value.replace(stand, MARK))
        elif isinstance(value, bytes):
            setattr(node, attribute, value.replace(stand.encode(), MARK.encode()))


def parsed(source: str) -> ast.Module:
    stand = stand_in(source)
    tree = ast.parse(MARKED.sub(stand, source))
    for node in walk(tree):
        renamed(node)
        restored(node, stand)
    return tree
