import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, Fix, error_at, help_only
from typethon.libraries.sqlite3.prelude import (
    CLASSES,
    CONNECT,
    CONNECTION,
    CURSOR,
    IMPORTS,
    NAMES,
    PRELUDE,
    SCOPE,
)
from typethon.middle.natives import built
from typethon.syntax.annotation_parts import last_name
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.import_forms import (
    defined_names,
    defining_statement,
    imports_module,
    reads_module,
    unfold_imports,
)
from typethon.syntax.imports import loads_from
from typethon.syntax.new_nodes import assigning, called, loaded
from typethon.syntax.statements import after_imports, assigned_target
from typethon.syntax.walk import Transformer, walk

MODULE = "sqlite3"
RENAMED = {"connect": CONNECT, "Connection": CONNECTION, "Cursor": CURSOR, **CLASSES}
SUPPORTED = "connect, Connection, Cursor, " + ", ".join(CLASSES)
ROW = "`sqlite3.Row` is not supported: columns have no type until a row is read as a typed tuple"
ROW_FIX = help_only("read `rows: list[tuple[int, str]] = cur.fetchall()`")
CONNECTING = "a connection in a `with` is bound to a name, alone"
CONNECTING_FIX = help_only("write `with sqlite3.connect(path) as conn:`")
IMPORT_FIX = help_only("write `import sqlite3` and use `sqlite3.NAME`")


def scoped(e: ast.expr) -> ast.expr:
    return called(SCOPE, [e], e)


class Rewriter(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors

    def refuse(self, node: ast.AST, message: str, fix: Fix | None = None) -> None:
        self.errors.unresolved(node, message, fix)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if not reads_module(node.value, MODULE):
            self.generic_visit(node)
            return node
        if node.attr == "Row":
            self.refuse(node, ROW, ROW_FIX)
        elif node.attr not in RENAMED or not isinstance(node.ctx, ast.Load):
            self.refuse(node, f"`sqlite3.{node.attr}` is not supported", help_only(f"it has {SUPPORTED}"))
        return placed(ast.Name(RENAMED.get(node.attr, node.attr), node.ctx), node)

    def visit_Name(self, node: ast.Name) -> ast.Name:
        if reads_module(node, MODULE):
            self.refuse(node, "`sqlite3` is used only as `sqlite3.NAME`", help_only("write `sqlite3.connect`"))
        return node


class Scopes(Transformer):
    def __init__(self, errors: Diagnostics, tree: ast.Module) -> None:
        self.errors = errors
        assigns = [n for n in walk(tree) if isinstance(n, ast.Assign | ast.AnnAssign)]
        self.types: set[str | None] = {CONNECTION}
        self.types |= {last_name(assigned_target(n)) for n in assigns if self.mentions(n.value) and not calls(n.value)}
        functions = [n for n in walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
        self.makers = {CONNECT, *(f.name for f in functions if self.mentions(f.returns))}
        self.held = {last_name(assigned_target(n)) for n in assigns if self.makes(n.value)}
        self.held |= {
            last_name(n.target) for n in assigns if isinstance(n, ast.AnnAssign) and self.mentions(n.annotation)
        }
        self.held |= {n.arg for n in walk(tree) if isinstance(n, ast.arg) and self.mentions(n.annotation)}

    def mentions(self, e: ast.expr | None) -> bool:
        return e is not None and any(isinstance(n, ast.Name) and n.id in self.types for n in walk(e))

    def makes(self, e: ast.expr | None) -> bool:
        return isinstance(e, ast.Call) and last_name(e.func) in self.makers

    def visit_With(self, node: ast.With) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        connecting = [item for item in node.items if self.makes(item.context_expr)]
        if connecting:
            return self.opened(node, connecting[0])
        for item in node.items:
            if item.optional_vars is None and last_name(item.context_expr) in self.held:
                item.context_expr = scoped(item.context_expr)
        return node

    def opened(self, node: ast.With, item: ast.withitem) -> ast.stmt | list[ast.stmt]:
        target = item.optional_vars
        if len(node.items) > 1 or not isinstance(target, ast.Name):
            with self.errors.within():
                raise error_at(node, Code.UNSUPPORTED_SYNTAX, CONNECTING, CONNECTING_FIX)
            return node
        opening = assigning(target.id, item.context_expr, target)
        item.context_expr, item.optional_vars = scoped(loaded(target.id, target)), None
        return [opening, node]


def calls(e: ast.expr | None) -> bool:
    return isinstance(e, ast.Call)


def sqlite_imports(tree: ast.Module) -> list[ast.Import | ast.ImportFrom]:
    imports = [node for node in tree.body if isinstance(node, ast.Import | ast.ImportFrom)]
    return [node for node in imports if imports_module(ast.Module([node], []), MODULE)]


def check_imports(found: list[ast.Import | ast.ImportFrom], errors: Diagnostics, executable: bool) -> None:
    for node in found:
        with errors.within():
            if not executable:
                raise error_at(node, Code.UNRESOLVED_IMPORT, "`sqlite3` is not available in an extension module")
            if isinstance(node, ast.ImportFrom):
                names = ", ".join(f"`sqlite3.{a.name}`" for a in node.names)
                raise error_at(
                    node, Code.INVALID_IMPORT, f"{names} is not available, or its name is defined again", IMPORT_FIX
                )


def without_sqlite(tree: ast.Module) -> None:
    kept: list[ast.stmt] = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            node.names = [a for a in node.names if a.name != MODULE]
        emptied = isinstance(node, ast.Import) and not node.names
        if not emptied and not loads_from(node, (MODULE,)):
            kept.append(node)
    tree.body = kept


def check_names(tree: ast.Module, errors: Diagnostics) -> None:
    for name in sorted(defined_names(tree) & set(NAMES)):
        node = defining_statement(tree, name)
        with errors.within():
            message = f"`{name}` is a name `sqlite3` gives this program"
            raise error_at(node, Code.NAME_CONFLICT, message, help_only("choose another name"))


def collect_sqlite(tree: ast.Module, errors: Diagnostics, executable: bool) -> None:
    unfold_imports(tree, MODULE, RENAMED, errors)
    found = sqlite_imports(tree)
    if not found:
        return
    check_imports(found, errors, executable)
    check_names(tree, errors)
    found = errors.settled(tree, found)
    if not found:
        return
    without_sqlite(tree)
    errors.shown |= {made: f"{MODULE}.{name}" for name, made in RENAMED.items() if name != made}
    Rewriter(errors).visit(tree)
    Scopes(errors, tree).visit(tree)
    errors.settle(tree)
    at = after_imports(tree.body)
    tree.body[at:at] = built(IMPORTS + PRELUDE, anchor_of([found[0]]))
