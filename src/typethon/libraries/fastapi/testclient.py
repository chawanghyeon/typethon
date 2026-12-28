import ast

from typethon.syntax.expressions import named
from typethon.syntax.names import read_names
from typethon.syntax.statements import assigned_call, assigned_names

Function = ast.FunctionDef | ast.AsyncFunctionDef
TEST_MODULES = ("fastapi.testclient", "starlette.testclient")
TEST_ROOTS = ("pytest",)
TEST_CLIENTS = ("ASGITransport",)


def is_test_module(module: str) -> bool:
    return module in TEST_MODULES or module.split(".")[0] in TEST_ROOTS


def imported_tests(node: ast.stmt) -> set[str]:
    if isinstance(node, ast.ImportFrom) and not node.level and node.module:
        if is_test_module(node.module):
            return {a.asname or a.name for a in node.names}
        if node.module in ("httpx", "httpx2"):
            return {a.asname or a.name for a in node.names if a.name in TEST_CLIENTS}
    if isinstance(node, ast.Import):
        return {(a.asname or a.name.split(".")[0]) for a in node.names if is_test_module(a.name)}
    return set()


def called_clients(node: ast.stmt, names: set[str]) -> set[str]:
    call = assigned_call(node)
    if call is None or not named(call.func, names):
        return set()
    assert isinstance(node, ast.Assign | ast.AnnAssign)
    return set(assigned_names(node))


def names_in(nodes: list[ast.stmt]) -> set[str]:
    return {name for node in nodes for name in read_names(node)}


def root_name(e: ast.expr) -> str | None:
    while isinstance(e, ast.Call | ast.Attribute):
        e = e.func if isinstance(e, ast.Call) else e.value
    return e.id if isinstance(e, ast.Name) else None


def is_test_function(node: ast.stmt, names: set[str]) -> bool:
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return False
    if any(root_name(d) not in names for d in node.decorator_list):
        return False
    return bool(read_names(node) & names)


def dropped_functions(body: list[ast.stmt], names: set[str]) -> list[ast.stmt]:
    dropped = {id(n) for n in body if is_test_function(n, names)}
    while True:
        needed = names_in([n for n in body if id(n) not in dropped])
        again = {id(n) for n in body if id(n) in dropped and isinstance(n, Function) and n.name in needed}
        if not again:
            return [n for n in body if id(n) in dropped]
        dropped -= again


def pruned_import(node: ast.stmt, gone: set[str], used: set[str]) -> ast.stmt | None:
    if not isinstance(node, ast.Import | ast.ImportFrom):
        return node
    kept = [a for a in node.names if (a.asname or a.name.split(".")[0]) not in gone or (a.asname or a.name) in used]
    if len(kept) == len(node.names):
        return node
    node.names = kept
    return node if kept else None


def drop_tests(tree: ast.Module) -> None:
    names: set[str] = set()
    for node in tree.body:
        names |= imported_tests(node)
    if not names:
        return
    for node in tree.body:
        names |= called_clients(node, names)
    dropped = dropped_functions(tree.body, names)
    kept = [n for n in tree.body if all(n is not d for d in dropped) and not called_clients(n, names)]
    gone = names_in(dropped) | names
    used = names_in([n for n in kept if not isinstance(n, ast.Import | ast.ImportFrom)])
    pruned = [pruned_import(n, gone, used) for n in kept]
    tree.body = [n for n in pruned if n is not None]
