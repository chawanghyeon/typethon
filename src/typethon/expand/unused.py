import ast
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass

from typethon.syntax.astutil import is_shared, placed
from typethon.syntax.calls import calls_builtin
from typethon.syntax.names import identifiers, is_dunder
from typethon.syntax.walk import walk

Function = ast.FunctionDef | ast.AsyncFunctionDef
Definition = ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
class Part:
    owner: str
    method: str
    code: list[ast.AST]

    @property
    def name(self) -> str:
        return f"{self.owner}.{self.method}" if self.method else self.owner


def names_in(nodes: Iterable[ast.AST]) -> set[str]:
    found = set[str]()
    for node in (part for top in nodes for part in walk(top)):
        if isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.Attribute):
            found.add(node.attr)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.update(identifiers(node.value))
    return found


def own_methods(node: ast.ClassDef) -> list[Function]:
    return [m for m in node.body if isinstance(m, Function) and not is_dunder(m.name)]


def parts_of(node: Definition) -> list[Part]:
    if not isinstance(node, ast.ClassDef):
        return [Part(node.name, "", [node])]
    methods = own_methods(node)
    whole = [*node.bases, *node.decorator_list, *(s for s in node.body if s not in methods)]
    return [Part(node.name, "", whole), *(Part(node.name, m.name, [m]) for m in methods)]


def reached(parts: list[Part], names: set[str], chosen: Callable[[str], list[str]]) -> set[str]:
    found = set[str]()
    while now := [p for p in parts if p.owner in names and (not p.method or p.method in names or p.name in names)]:
        found.update(p.name for p in now)
        parts = [p for p in parts if p.name not in found]
        names |= names_in(node for p in now for node in p.code)
        names.update(other for p in now for other in chosen(p.name))
    return found


def read_as_mapping(nodes: Iterable[ast.AST]) -> set[str]:
    parts = [part for top in nodes for part in walk(top)]
    spread = any(isinstance(part, ast.Dict) and None in part.keys for part in parts)
    return {"keys"} if spread or any(calls_builtin(p, "dict") for p in parts if isinstance(p, ast.expr)) else set()


def drop_unused(tree: ast.Module, called: Collection[str], chosen: Callable[[str], list[str]]) -> None:
    library = [n for n in tree.body if isinstance(n, Definition) and is_shared(n)]
    if not library:
        return
    rest = [n for n in tree.body if not (isinstance(n, Definition) and is_shared(n))]
    parts = [part for node in library for part in parts_of(node)]
    kept = reached(parts, names_in(rest) | read_as_mapping(rest) | {*called}, chosen)
    gone = {id(n) for n in library if n.name not in kept}
    tree.body = [n for n in tree.body if id(n) not in gone]
    for node in library:
        if isinstance(node, ast.ClassDef) and id(node) not in gone:
            idle = {id(m) for m in own_methods(node) if f"{node.name}.{m.name}" not in kept}
            node.body = [s for s in node.body if id(s) not in idle] or [placed(ast.Pass(), node)]
