import ast
import builtins
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence

from typethon.syntax.declarations import defines, functions_by_name
from typethon.syntax.expressions import IMPURE, access_path, changes_part, named
from typethon.syntax.names import read_names
from typethon.syntax.needless_locks import last_name
from typethon.syntax.rebinding import FUNCTIONS
from typethon.syntax.scopes import bound_names, global_names
from typethon.syntax.statements import assigned_target, assigned_value
from typethon.syntax.walk import walk

MAKERS = ("__init__", "__post_init__")
UNCHANGING = ("bool", "bytes", "float", "int", "str")
QUIET_BUILTINS = frozenset(dir(builtins)) - {"delattr", "eval", "exec", "next", "setattr"}
QUIET_METHODS = frozenset(dir(str)) | {"copy", "get", "items", "keys", "values"}
MADE = (*IMPURE, ast.List, ast.Dict, ast.Set)


def without_own_store(s: ast.stmt) -> ast.AST:
    value = assigned_value(s)
    target = assigned_target(s) if isinstance(s, ast.Assign | ast.AnnAssign) else None
    own = isinstance(target, ast.Attribute) and named(target.value, ("self",))
    return value if own and value is not None else s


def runs(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> list[ast.AST]:
    if isinstance(node, ast.ClassDef):
        makers = [f for name, f in functions_by_name(node.body).items() if name in MAKERS]
        return [*node.bases, *(part for f in makers for part in runs(f))]
    return [without_own_store(s) for s in node.body] if node.name in MAKERS else [*node.body]


def bodies_by_name(tree: ast.Module) -> dict[str, list[ast.AST]]:
    found: dict[str, list[ast.AST]] = defaultdict(list)
    for node in walk(tree):
        if defines(node):
            found[node.name] += runs(node)
    return found


def is_made(s: ast.stmt) -> bool:
    value = assigned_value(s)
    return value is not None and any(isinstance(n, MADE) for n in walk(value))


def changing_names(tree: ast.Module) -> set[str]:
    held = {name for s in tree.body if is_made(s) for name in bound_names(s)}
    roots = [access_path(n)[0] for n in walk(tree) if changes_part(n)]
    return held | global_names(walk(tree)) | {e.id for e in roots if isinstance(e, ast.Name)}


class Effects:
    def __init__(self, tree: ast.Module, function: ast.AST) -> None:
        inner = [f for f in walk(function) if isinstance(f, FUNCTIONS) and f is not function]
        own = bound_names(function) - global_names(walk(function))
        self.shared = (changing_names(tree) - own) | {name for f in inner for name in read_names(f) & own}
        self.unchanging = {a.arg for a in walk(function) if isinstance(a, ast.arg) and named(a.annotation, UNCHANGING)}
        self.bodies = bodies_by_name(tree)

    def reached(self, parts: Iterable[ast.AST]) -> Iterator[ast.AST]:
        todo, seen = [*parts], set[str]()
        for part in todo:
            for n in walk(part):
                yield n
                name = last_name(n) or ""
                if name in self.bodies and name not in seen:
                    seen.add(name)
                    todo += self.bodies[name]

    def is_loud(self, n: ast.AST) -> bool:
        if isinstance(n, ast.Call):
            name = last_name(n.func) or ""
            known = QUIET_METHODS if isinstance(n.func, ast.Attribute) else QUIET_BUILTINS
            return name not in known and name not in self.bodies
        return isinstance(n, ast.Global | ast.Nonlocal | ast.AugAssign | ast.Await) or changes_part(n)

    def may_change(self, run: Sequence[ast.AST], read: ast.expr) -> bool:
        names = read_names(read)
        shared = any(isinstance(n, ast.Name) and n.id in self.shared for n in self.reached([read]))
        parts = set[str]() if isinstance(read, ast.Name) else names - self.unchanging
        steps = [n for n in run if shared or parts & read_names(n)]
        given = {n.target.id for n in run if isinstance(n, ast.NamedExpr)}
        return bool(given & names) or any(map(self.is_loud, self.reached(steps)))
