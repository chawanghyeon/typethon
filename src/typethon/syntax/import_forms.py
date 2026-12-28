import ast
from collections.abc import Callable, Container, Mapping
from typing import TypeGuard

from typethon.diagnostics.errors import Diagnostics
from typethon.syntax.astutil import placed, stands_for, write_as
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import access_path, dotted_name, named
from typethon.syntax.imports import Imported, imported_by, imports_in, is_emptied, loads_from, taken_imports
from typethon.syntax.names import is_store
from typethon.syntax.new_nodes import loaded, module_import, part_of
from typethon.syntax.scopes import SLOT, Bound, Function, bound_within, names_held_in, names_module
from typethon.syntax.walk import Transformer, visit_items, walk

OWN = "own_name"


def whole_names(tree: ast.Module) -> set[str]:
    return {i.local for i in imports_in(tree) if i.whole and stands_for(i.statement) is i.statement}


def mark_own_names(tree: ast.Module, modules: Container[str]) -> None:
    own = set[str]().union(*bound_within(tree).values()) - whole_names(tree)
    for node in walk(tree):
        if named(node, own) and node.id in modules and not names_module(node):
            vars(node)[OWN] = True


def mark_parameters(tree: ast.Module) -> None:
    given = bound_within(tree).get(Bound.PARAMETER, set())
    for node in walk(tree):
        if named(node, given):
            vars(node)[OWN] = True


def reads_module(e: ast.AST, module: str) -> TypeGuard[ast.Name]:
    return named(e, (module,)) and OWN not in vars(e)


def member_path(e: ast.expr) -> str:
    return "" if OWN in vars(access_path(e)[0]) else dotted_name(e) or ""


def imported_path(e: ast.expr, imported: Mapping[str, str]) -> str | None:
    path = dotted_name(e)
    if path is None:
        return None
    owner, _, last = path.rpartition(".")
    return imported.get(path) or (f"{imported[owner]}.{last}" if owner in imported else None)


def plain_import(stmt: ast.stmt, module: str) -> bool:
    return isinstance(stmt, ast.Import) and all(i.module == module and not i.renamed for i in imported_by(stmt))


def dropped_imports(tree: ast.Module, module: str) -> tuple[int, ast.stmt] | None:
    start = next((i for i, s in enumerate(tree.body) if plain_import(s, module)), None)
    if start is None:
        return None
    anchor = tree.body[start]
    tree.body = [s for s in tree.body if not plain_import(s, module)]
    return start, anchor


def module_reads(tree: ast.AST, module: str) -> list[ast.Attribute]:
    return [n for n in walk(tree) if isinstance(n, ast.Attribute) and reads_module(n.value, module)]


def imports_module(tree: ast.Module, module: str) -> bool:
    return any(i.module == module for i in imports_in(tree))


def reads_member(e: ast.expr, module: str, name: str) -> bool:
    return isinstance(e, ast.Attribute) and reads_module(e.value, module) and e.attr == name


def module_named(module: str, node: ast.AST) -> ast.expr:
    root, *parts = module.split(".")
    owner: ast.expr = loaded(root, node)
    vars(owner)[SLOT] = f"${root}"
    for part in parts:
        owner = part_of(owner, part, node)
    return owner


class Unfolding(Transformer):
    def __init__(self, module: str, members: dict[str, str | None]) -> None:
        self.module = module
        self.members = members

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id not in self.members or not isinstance(node.ctx, ast.Load) or names_module(node):
            return node
        member = self.members[node.id]
        owner = module_named(self.module, node)
        made = owner if member is None else part_of(owner, member, node)
        write_as(made, node)
        return made

    def scoped(self, node: Function) -> ast.AST:
        hidden = names_held_in(node)
        members = {n: m for n, m in self.members.items() if n not in hidden}
        Unfolding(self.module, members).generic_visit(node)
        return node

    visit_FunctionDef = visit_AsyncFunctionDef = visit_Lambda = scoped


def defined_names(tree: ast.Module) -> set[str]:
    stored = {n.id for s in tree.body if not defines(s) for n in walk(s) if is_store(n)}
    return stored | {s.name for s in tree.body if defines(s)}


def defining_statement(tree: ast.Module, name: str) -> ast.stmt:
    return next(n for n in tree.body if name in defined_names(ast.Module([n], [])))


def local_name(alias: ast.alias) -> str:
    return alias.asname or alias.name


def imports_name(tree: ast.Module, module: str, name: str) -> bool:
    return any(not i.whole and i.module == module and i.path == i.name == name for i in imports_in(tree))


def taken_aliases(stmt: ast.Import | ast.ImportFrom, taken: Callable[[ast.alias], bool]) -> list[ast.alias]:
    wanted = [a for a in stmt.names if taken(a)]
    stmt.names = [a for a in stmt.names if a not in wanted]
    return wanted


def whole_imports(tree: ast.Module, packages: Container[str | None], modules: Container[str]) -> None:
    tree.body = [made for stmt in tree.body for made in unfolded(stmt, packages, modules)]


def unfolded(stmt: ast.stmt, packages: Container[str | None], modules: Container[str]) -> list[ast.stmt]:
    if not loads_from(stmt, packages):
        return [stmt]
    package = stmt.module
    taken = taken_aliases(stmt, lambda alias: f"{package}.{alias.name}" in modules)
    made: list[ast.stmt] = [
        placed(ast.Import([ast.alias(f"{package}.{alias.name}", local_name(alias))]), stmt) for alias in taken
    ]
    return [*made, stmt] if stmt.names else made


def standing_in(module: str, stmt: ast.stmt) -> ast.Import:
    made = module_import(module.partition(".")[0], stmt)
    write_as(made, stmt)
    return made


def put_module_before(tree: ast.Module, taken: list[Imported], module: str) -> None:
    statements = [i.statement for i in taken]
    body: list[ast.stmt] = []
    for stmt in tree.body:
        body += [standing_in(module, stmt)] if stmt in statements else []
        body += [] if is_emptied(stmt) else [stmt]
    tree.body = body


def unfold_imports(tree: ast.Module, module: str, names: Container[str], errors: Diagnostics) -> None:
    defined = defined_names(tree)
    twice = {i.name for i in imports_in(tree) if not i.whole and i.renamed and i.module == module}

    def reached(i: Imported) -> bool:
        if not i.absolute or i.module != module or i.path in defined:
            return False
        return i.renamed or i.path in twice if i.whole else i.name in names

    taken = taken_imports(tree, reached)
    put_module_before(tree, taken, module)
    if taken:
        members = {i.path: None if i.whole else i.name for i in taken}
        visit_items(tree, Unfolding(module, members).visit, errors)


def rewrites_module(
    tree: ast.Module, module: str, names: Container[str], rewriter: Transformer, errors: Diagnostics
) -> bool:
    if not imports_module(tree, module):
        return False
    unfold_imports(tree, module, names, errors)
    rewriter.visit(tree)
    errors.settle(tree)
    return True
