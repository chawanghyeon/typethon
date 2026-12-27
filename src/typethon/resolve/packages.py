import ast

from typethon.resolve.decided import Place
from typethon.syntax.astutil import placed
from typethon.syntax.imports import PACKAGE, Imported, imported_by
from typethon.syntax.new_nodes import assigning


def alone(i: Imported) -> ast.stmt:
    if isinstance(i.statement, ast.Import):
        return placed(ast.Import([i.alias]), i.statement)
    return placed(ast.ImportFrom(i.statement.module, [i.alias], i.statement.level), i.statement)


def loads(stmt: ast.stmt, place: Place, known: dict[str, str]) -> list[ast.stmt]:
    made: list[ast.stmt] = []
    for i in imported_by(stmt):
        if not place.is_package(i):
            made.append(alone(i))
        elif known.get(i.local) != i.bound or i.bound != i.qualified:
            again = known.get(i.local) == i.bound
            name = f"$loaded{len(known)}" if again else i.local
            made.append(assigning(name, place.libraries.loaded_package(i), stmt))
            known[name] = i.bound
    return made


def load_packages(tree: ast.Module, place: Place) -> None:
    body: list[ast.stmt] = []
    known: dict[str, str] = {}
    for stmt in tree.body:
        held = any(map(place.is_package, imported_by(stmt)))
        if held and place.executable:
            vars(stmt)[PACKAGE] = True
        body += loads(stmt, place, known) if held and not place.executable else [stmt]
    tree.body = body
