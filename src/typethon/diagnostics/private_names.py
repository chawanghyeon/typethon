import ast
import re
from functools import cache

PRIVATE = re.compile(r"\b__\w+(?<!__)\b")
NAMING = ("id", "attr", "name", "rest")


def private_name(name: str, owner: str) -> str:
    own = owner.lstrip("_")
    return f"_{own}{name}" if own and PRIVATE.fullmatch(name) else name


def as_spelled(text: str, owner: str) -> str:
    own = owner.lstrip("_")
    return re.sub(rf"\b_{own}(__\w+)(?<!__)\b(?!=)", r"\1", text) if own else text


def name_privately(node: ast.AST, owner: str) -> None:
    for field in () if isinstance(node, ast.alias) else NAMING:
        held = getattr(node, field, None)
        if isinstance(held, str):
            setattr(node, field, private_name(held, owner))
    if isinstance(node, ast.arg):
        node.arg = private_name(node.arg, owner)
    elif isinstance(node, ast.Global | ast.Nonlocal):
        node.names = [private_name(name, owner) for name in node.names]
    elif isinstance(node, ast.alias) and private_name(node.asname or node.name, owner) != (node.asname or node.name):
        node.asname = private_name(node.asname or node.name, owner)


def written_tree(source: str) -> ast.Module:
    tree = ast.parse(source)
    work: list[tuple[ast.AST, str]] = [(tree, "")] if PRIVATE.search(source) else []
    while work:
        node, around = work.pop()
        inner = node.name if isinstance(node, ast.ClassDef) else around
        name_privately(node, around)
        work += [(part, inner if isinstance(part, ast.stmt) else around) for part in ast.iter_child_nodes(node)]
    return tree


@cache
def class_places(source: str) -> list[tuple[int, int, str]]:
    try:
        nodes = list(ast.walk(ast.parse(source))) if PRIVATE.search(source) else []
    except SyntaxError:
        return []
    return [(n.lineno, n.end_lineno or n.lineno, n.name) for n in nodes if isinstance(n, ast.ClassDef)]


def class_at(source: str, line: int) -> str:
    around = [(first, name) for first, last, name in class_places(source) if first < line <= last]
    return max(around, default=(0, ""))[1]


def read_at(source: str, line: int, text: str) -> ast.expr:
    made = ast.parse(text, mode="eval")
    for node in ast.walk(made) if PRIVATE.search(text) else ():
        name_privately(node, class_at(source, line))
    return made.body
