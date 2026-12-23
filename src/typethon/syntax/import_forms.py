import ast
from collections.abc import Callable, Container
from functools import partial

from typethon.diagnostics.errors import Diagnostics
from typethon.syntax.astutil import (
    bound_in,
    defines,
    imports_from,
    is_store,
    loaded,
    module_import,
    named,
    part_of,
    write_as,
)
from typethon.syntax.walk import Transformer, walk


def plain_import(stmt: ast.stmt, module: str) -> bool:
    return isinstance(stmt, ast.Import) and all(a.name == module and a.asname in (None, module) for a in stmt.names)


def dropped_imports(tree: ast.Module, module: str) -> tuple[int, ast.stmt] | None:
    start = next((i for i, s in enumerate(tree.body) if plain_import(s, module)), None)
    if start is None:
        return None
    anchor = tree.body[start]
    tree.body = [s for s in tree.body if not plain_import(s, module)]
    return start, anchor


def module_reads(tree: ast.AST, module: str) -> list[ast.Attribute]:
    return [n for n in walk(tree) if isinstance(n, ast.Attribute) and named(n.value, (module,))]


def imported_modules(tree: ast.Module) -> list[str]:
    return [a.name for s in tree.body if isinstance(s, ast.Import) for a in s.names]


def imports_module(tree: ast.Module, module: str) -> bool:
    return module in imported_modules(tree) or any(imports_from(s, module) for s in tree.body)


def reads_member(e: ast.expr, module: str, name: str) -> bool:
    return isinstance(e, ast.Attribute) and named(e.value, (module,)) and e.attr == name


class Unfolding(Transformer):
    def __init__(self, module: str, members: dict[str, str | None]) -> None:
        self.module = module
        self.members = members

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id not in self.members or not isinstance(node.ctx, ast.Load):
            return node
        member = self.members[node.id]
        owner = loaded(self.module, node)
        made = owner if member is None else part_of(owner, member, node)
        write_as(made, node)
        return made

    def scoped(self, node: ast.AST) -> ast.AST:
        hidden = set().union(*bound_in(node))
        Unfolding(self.module, {n: m for n, m in self.members.items() if n not in hidden}).generic_visit(node)
        return node

    visit_FunctionDef = visit_AsyncFunctionDef = visit_Lambda = scoped


def defined_names(tree: ast.Module) -> set[str]:
    stored = {n.id for s in tree.body if not defines(s) for n in walk(s) if is_store(n)}
    return stored | {s.name for s in tree.body if defines(s)}


def defining_statement(tree: ast.Module, name: str) -> ast.stmt:
    return next(n for n in tree.body if name in defined_names(ast.Module([n], [])))


def local_name(alias: ast.alias) -> str:
    return alias.asname or alias.name


def imported_member(defined: Container[str], names: Container[str] | None, module: str, a: ast.alias) -> bool:
    return local_name(a) not in defined and (renames(a, module) if names is None else a.name in names)


def imports_name(tree: ast.Module, module: str, name: str) -> bool:
    froms = [s for s in tree.body if imports_from(s, module)]
    return any(local_name(a) == a.name == name for s in froms for a in s.names)


def taken_aliases(stmt: ast.Import | ast.ImportFrom, taken: Callable[[ast.alias], bool]) -> list[ast.alias]:
    wanted = [a for a in stmt.names if taken(a)]
    stmt.names = [a for a in stmt.names if a not in wanted]
    return wanted


def unfold_imports(tree: ast.Module, module: str, names: Container[str]) -> None:
    defined = defined_names(tree)
    members: dict[str, str | None] = {}
    body: list[ast.stmt] = []
    for stmt in tree.body:
        named = isinstance(stmt, ast.ImportFrom) and stmt.module == module and stmt.level == 0
        if not named and not isinstance(stmt, ast.Import):
            body.append(stmt)
            continue
        assert isinstance(stmt, ast.Import | ast.ImportFrom)
        fits = partial(imported_member, defined, names if named else None, module)
        wanted = taken_aliases(stmt, fits)
        members |= {local_name(a): a.name if named else None for a in wanted}
        if wanted:
            body.append(module_import(module, stmt))
        body += [stmt] if stmt.names else []
    tree.body = body
    if members:
        Unfolding(module, members).visit(tree)


def renames(alias: ast.alias, module: str) -> bool:
    return alias.name == module and alias.asname not in (None, module)


def rewrites_module(
    tree: ast.Module, module: str, names: Container[str], rewriter: Transformer, errors: Diagnostics
) -> bool:
    if not imports_module(tree, module):
        return False
    unfold_imports(tree, module, names)
    rewriter.visit(tree)
    errors.abort_if_errors()
    return True
