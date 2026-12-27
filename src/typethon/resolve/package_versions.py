import ast
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.middle.function_names import UNKNOWN
from typethon.syntax.astutil import placed
from typethon.syntax.calls import sole_argument
from typethon.syntax.expressions import dotted_name, is_none, string_literal
from typethon.syntax.import_forms import imported_path
from typethon.syntax.imports import Imported, drop_imports, imports_in
from typethon.syntax.names import read_names
from typethon.syntax.new_nodes import called, declaring
from typethon.syntax.statements import assigned_name, assigned_value, caught_classes
from typethon.syntax.walk import Transformer, walk

VERSION = "version"
READER = "$version_"
MISSING = "PackageNotFoundError"
CATCHES = (MISSING, "ModuleNotFoundError", "ImportError", "Exception")
READ = "`importlib.metadata` is read when the program is compiled, for `version(NAME)` with the name written out"


def path_of(i: Imported, module: str) -> str | None:
    if i.whole:
        return module if i.module == module else None
    return i.qualified if i.qualified in (module, f"{module}.{VERSION}", f"{module}.{MISSING}") else None


@dataclass(frozen=True)
class Facts:
    module: str
    package: str
    compiled: bool = True

    def found(self, name: str) -> str | None:
        try:
            return version(name)
        except (PackageNotFoundError, ValueError):
            return None


class Versions(Transformer):
    def __init__(self, tree: ast.Module, facts: Facts) -> None:
        self.facts = facts
        self.local = {i.path: path for i in imports_in(tree) if (path := path_of(i, facts.module)) is not None}
        self.absent = False

    def named(self, e: ast.expr) -> str | None:
        return imported_path(e, self.local)

    def reads(self, node: ast.Call) -> bool:
        return self.named(node.func) == f"{self.facts.module}.{VERSION}"

    def visit_Name(self, node: ast.Name) -> ast.expr:
        return placed(ast.Constant(self.facts.package), node) if node.id == "__package__" else node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if not self.reads(node) or not self.facts.compiled:
            return node
        name = string_literal(sole_argument(node) or node.func)
        if name is None:
            advice = help_only("write the name of the package as a text")
            vars(node)[MISSING] = error_at(node, Code.UNSUPPORTED_SYNTAX, READ, advice)
            return node
        found = self.facts.found(name)
        self.absent = self.absent or found is None
        if found is None:
            vars(node)[MISSING] = not_installed(node, name)
        return node if found is None else placed(ast.Constant(found), node)

    def catches(self, handler: ast.ExceptHandler) -> bool:
        names = [self.named(e) or dotted_name(e) or "" for e in caught_classes(handler)]
        if handler.name is not None:
            return False
        return not names or any(n.removeprefix(f"{self.facts.module}.") in CATCHES for n in names)

    def visit_Try(self, node: ast.Try) -> ast.stmt | list[ast.stmt]:
        before, self.absent = self.absent, False
        node.body = [made for s in node.body for made in self.each(s)]
        lost, self.absent = self.absent, before
        for part in (node.handlers, node.orelse, node.finalbody):
            for s in part:
                self.visit(s)
        handler = next((h for h in node.handlers if self.catches(h)), None)
        if handler is None or node.finalbody:
            self.absent = self.absent or lost
            return node
        if lost and missing_first(node.body[0]):
            return handler.body
        return [*node.body, *node.orelse] if all(cannot_raise(s) for s in node.body) else node

    def each(self, s: ast.stmt) -> list[ast.stmt]:
        made = self.visit(s)
        return made if isinstance(made, list) else [made]


def not_installed(node: ast.Call, name: str) -> CompileError:
    message = f"no package `{name}` is installed beside the Python that compiles this program"
    advice = "install it, or catch `PackageNotFoundError` around this call"
    return error_at(node, Code.UNRESOLVED_REFERENCE, message, help_only(advice))


def missing_first(s: ast.stmt) -> bool:
    return any(MISSING in vars(n) for n in walk(s) if isinstance(n, ast.Call))


def cannot_raise(s: ast.stmt) -> bool:
    held = s.value if isinstance(s, ast.Assign | ast.AnnAssign | ast.Return) else None
    return isinstance(held, ast.Constant)


class Refusals(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        problem = vars(node).get(MISSING)
        if problem is None:
            return node
        self.errors.record(problem)
        return placed(ast.Name(UNKNOWN, ast.Load()), node)


def assigned_alone(block: list[ast.stmt], name: str | None) -> ast.expr | None:
    found = assigned_name(block[0]) if len(block) == 1 else None
    return assigned_value(block[0]) if found is not None and name in (None, found) else None


def read_once(node: ast.Try) -> list[ast.stmt]:
    name = assigned_name(node.body[0])
    blocks = [node.body, *(h.body for h in node.handlers)]
    values = [value for block in blocks if (value := assigned_alone(block, name)) is not None]
    if name is None or len(values) != len(blocks) or node.orelse or node.finalbody:
        return [node]
    for block, value in zip(blocks, values, strict=True):
        block[:] = [placed(ast.Return(value), block[0])]
    text = placed(ast.Name("str", ast.Load()), node)
    returns = placed(ast.BinOp(text, ast.BitOr(), placed(ast.Constant(None), node)), node)
    reader = ast.FunctionDef(
        READER + name,
        ast.arguments([], [], None, [], [], None, []),
        [node],
        [],
        returns if any(map(is_none, values)) else text,
    )
    return [placed(reader, node), declaring(name, None, called(READER + name, [], node), node)]


def read_while_loading(tree: ast.Module, versions: Versions) -> None:
    body: list[ast.stmt] = []
    for s in tree.body:
        reads = isinstance(s, ast.Try) and any(isinstance(n, ast.Call) and versions.reads(n) for n in walk(s))
        body += read_once(s) if reads and isinstance(s, ast.Try) else [s]
    tree.body = body


def write_versions(tree: ast.Module, facts: Facts, errors: Diagnostics) -> None:
    versions = Versions(tree, facts)
    if not versions.local:
        return
    tree.body = [made for s in tree.body for made in versions.each(s)]
    if not facts.compiled:
        read_while_loading(tree, versions)
        return
    Refusals(errors).visit(tree)
    used = read_names(tree)
    drop_imports(tree, lambda i: path_of(i, facts.module) is not None and i.local not in used)
