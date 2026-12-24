import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.natives import built
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.expressions import is_none
from typethon.syntax.import_forms import reads_member
from typethon.syntax.new_nodes import called, constants_at
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer

MODULE, ENVIRON = "os", "environ"
MADE = "_os_environ_"
SHOWN = {
    f"{MADE}set": "os.environ[...]",
    f"{MADE}joined": "os.environ[...]",
    f"{MADE}delete": "os.environ[...]",
    f"{MADE}setdefault": "os.environ.setdefault",
    f"{MADE}pop": "os.environ.pop",
    f"{MADE}pop_or": "os.environ.pop",
    f"{MADE}pop_none": "os.environ.pop",
    f"{MADE}update": "os.environ.update",
}
ENVIRON_WRITES = (
    "`os.environ` is changed one key at a time in typethon",
    "write `os.environ[key] = value`, `del os.environ[key]`, or a call of `setdefault`, `pop` or `update(d)`",
)
ENVIRON_READ_ONLY = (
    "`os.environ` is read only in an extension module, as the Python that imports it keeps a copy of its own",
    "change `os.environ` in the Python code, or change a copy, as `env = dict(os.environ)`",
)
METHODS = {("setdefault", 2): "setdefault", ("pop", 1): "pop", ("pop", 2): "pop_or", ("update", 1): "update"}
SOURCE = """
def _os_environ_set(value: str, key: str) -> None:
    ttw__native_fs_setenv(key, value)


def _os_environ_joined(more: str, key: str) -> None:
    ttw__native_fs_setenv(key, os.environ[key] + more)


def _os_environ_delete(key: str) -> None:
    if key not in os.environ:
        raise KeyError(key)
    ttw__native_fs_unsetenv(key)


def _os_environ_setdefault(key: str, value: str) -> str:
    held = os.environ.get(key)
    if held is not None:
        return held
    ttw__native_fs_setenv(key, value)
    return value


def _os_environ_pop(key: str) -> str:
    held = os.environ[key]
    ttw__native_fs_unsetenv(key)
    return held


def _os_environ_pop_none(key: str) -> str | None:
    held = os.environ.get(key)
    if held is not None:
        ttw__native_fs_unsetenv(key)
    return held


def _os_environ_pop_or(key: str, default: str) -> str:
    held = _os_environ_pop_none(key)
    return default if held is None else held


def _os_environ_update(changes: dict[str, str]) -> None:
    for key, value in changes.items():
        ttw__native_fs_setenv(key, value)
"""


def reads_environ(e: ast.expr) -> bool:
    return reads_member(e, MODULE, ENVIRON)


class EnvironWrites(Transformer):
    def __init__(self) -> None:
        self.written = False

    def write(self, name: str, args: list[ast.expr], node: ast.AST) -> ast.Call:
        self.written = True
        return called(f"{MADE}{name}", args, node)

    def key_of(self, target: ast.expr) -> ast.expr | None:
        return target.slice if isinstance(target, ast.Subscript) and reads_environ(target.value) else None

    def visit_Assign(self, node: ast.Assign) -> ast.stmt:
        self.generic_visit(node)
        key = self.key_of(node.targets[0])
        if key is None or len(node.targets) > 1:
            return node
        return placed(ast.Expr(self.write("set", [node.value, key], node)), node)

    def visit_AugAssign(self, node: ast.AugAssign) -> ast.stmt:
        self.generic_visit(node)
        key = self.key_of(node.target)
        if not isinstance(key, ast.Constant | ast.Name) or not isinstance(node.op, ast.Add):
            return node
        return placed(ast.Expr(self.write("joined", [node.value, key], node)), node)

    def visit_Delete(self, node: ast.Delete) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        keys = [self.key_of(target) for target in node.targets]
        if all(key is None for key in keys):
            return node
        return [
            placed(ast.Delete([target]) if key is None else ast.Expr(self.write("delete", [key], target)), target)
            for key, target in zip(keys, node.targets, strict=True)
        ]

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        func = node.func
        if not isinstance(func, ast.Attribute) or not reads_environ(func.value):
            return node
        if func.attr == "update" and node.keywords and all(kw.arg for kw in node.keywords) and not node.args:
            names: list[ast.expr | None] = [*constants_at([kw.arg for kw in node.keywords], node)]
            node.args = [placed(ast.Dict(names, [kw.value for kw in node.keywords]), node)]
            node.keywords = []
        made = METHODS.get((func.attr, len(node.args)))
        if made is None or node.keywords:
            return node
        if made == "pop_or" and is_none(node.args[1]):
            return self.write("pop_none", node.args[:1], node)
        return self.write(made, node.args, node)


def lower_writes(tree: ast.Module, errors: Diagnostics) -> None:
    writes = EnvironWrites()
    writes.visit(tree)
    if writes.written:
        errors.shown |= SHOWN
        at = after_imports(tree.body)
        tree.body[at:at] = built(SOURCE, anchor_of(tree.body))
