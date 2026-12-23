import ast
from collections.abc import Callable, Container

from typethon.diagnostics.errors import Diagnostics
from typethon.syntax.astutil import defines, is_store, loaded, module_import, named, part_of, write_as
from typethon.syntax.imports import Imported, imported_by, imports_in, is_emptied, taken_imports
from typethon.syntax.scopes import bound_in
from typethon.syntax.walk import Transformer, walk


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
    return [n for n in walk(tree) if isinstance(n, ast.Attribute) and named(n.value, (module,))]


def imported_modules(tree: ast.Module) -> list[str]:
    return [i.module for i in imports_in(tree) if i.whole]


def imports_module(tree: ast.Module, module: str) -> bool:
    return any(i.module == module for i in imports_in(tree))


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


def imports_name(tree: ast.Module, module: str, name: str) -> bool:
    return any(not i.whole and i.module == module and i.path == i.name == name for i in imports_in(tree))


def taken_aliases(stmt: ast.Import | ast.ImportFrom, taken: Callable[[ast.alias], bool]) -> list[ast.alias]:
    wanted = [a for a in stmt.names if taken(a)]
    stmt.names = [a for a in stmt.names if a not in wanted]
    return wanted


def put_module_before(tree: ast.Module, taken: list[Imported], module: str) -> None:
    statements = [i.statement for i in taken]
    body: list[ast.stmt] = []
    for stmt in tree.body:
        body += [module_import(module, stmt)] if stmt in statements else []
        body += [] if is_emptied(stmt) else [stmt]
    tree.body = body


def unfold_imports(tree: ast.Module, module: str, names: Container[str]) -> None:
    defined = defined_names(tree)

    def reached(i: Imported) -> bool:
        if not i.absolute or i.module != module or i.path in defined:
            return False
        return i.renamed if i.whole else i.name in names

    taken = taken_imports(tree, reached)
    put_module_before(tree, taken, module)
    if taken:
        Unfolding(module, {i.path: None if i.whole else i.name for i in taken}).visit(tree)


def rewrites_module(
    tree: ast.Module, module: str, names: Container[str], rewriter: Transformer, errors: Diagnostics
) -> bool:
    if not imports_module(tree, module):
        return False
    unfold_imports(tree, module, names)
    rewriter.visit(tree)
    errors.abort_if_errors()
    return True
