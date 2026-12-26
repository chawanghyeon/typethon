import ast
import re

from typethon.syntax.walk import walk

MADE, MARK = "ttw__", "$"
MARKED = re.compile(r"\$(?=\w)")
RENAMED = ("id", "name", "arg", "attr", "asname")


def made_name(name: str) -> str:
    return MARK + name[len(MADE) :] if name.startswith(MADE) else name


def hidden(name: str) -> bool:
    return name.startswith(MARK)


def renamed(node: ast.AST) -> None:
    for attribute in RENAMED:
        value = getattr(node, attribute, None)
        if isinstance(value, str):
            setattr(node, attribute, made_name(value))


def restored(node: ast.Constant) -> None:
    if isinstance(node.value, str):
        node.value = node.value.replace(MADE, MARK)
    elif isinstance(node.value, bytes):
        node.value = node.value.replace(MADE.encode(), MARK.encode())


def parsed(source: str) -> ast.Module:
    tree = ast.parse(MARKED.sub(MADE, source))
    for node in walk(tree):
        renamed(node)
        if isinstance(node, ast.Constant):
            restored(node)
    return tree
