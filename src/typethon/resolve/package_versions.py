import ast
import re
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.middle.program import UNKNOWN
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import dotted_name, string_literal
from typethon.syntax.imports import Imported, drop_imports, imports_in
from typethon.syntax.names import read_names
from typethon.syntax.statements import caught_classes
from typethon.syntax.walk import Transformer, walk

METADATA = "importlib.metadata"
VERSION = "version"
MISSING = "PackageNotFoundError"
CATCHES = (MISSING, "ModuleNotFoundError", "ImportError", "Exception")
SEPARATORS = re.compile(r"[-_.]+")
READ = "`importlib.metadata` is read when the program is compiled, for `version(NAME)` with the name written out"


def path_of(i: Imported) -> str | None:
    if i.whole:
        return METADATA if i.module == METADATA else None
    return i.qualified if i.qualified in (METADATA, f"{METADATA}.{VERSION}", f"{METADATA}.{MISSING}") else None


def normal(name: str) -> str:
    return SEPARATORS.sub("-", name).lower()


@dataclass(frozen=True)
class Facts:
    package: str
    own: Mapping[str, str]

    def found(self, name: str) -> str | None:
        own = {normal(given): text for given, text in self.own.items()}
        try:
            return own.get(normal(name)) or version(name)
        except (PackageNotFoundError, ValueError):
            return None


class Versions(Transformer):
    def __init__(self, tree: ast.Module, facts: Facts) -> None:
        self.facts = facts
        self.local = {i.path: path for i in imports_in(tree) if (path := path_of(i)) is not None}
        self.absent = False

    def named(self, e: ast.expr) -> str | None:
        path = dotted_name(e)
        if path is None:
            return None
        owner, _, last = path.rpartition(".")
        return self.local.get(path) or (f"{self.local[owner]}.{last}" if owner in self.local else None)

    def package(self, e: ast.expr) -> str | None:
        return self.facts.package if isinstance(e, ast.Name) and e.id == "__package__" else string_literal(e)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if self.named(node.func) != f"{METADATA}.{VERSION}":
            return node
        name = self.package(node.args[0]) if len(node.args) == 1 and not node.keywords else None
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
        return not names or any(n.removeprefix(f"{METADATA}.") in CATCHES for n in names)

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


def write_versions(tree: ast.Module, facts: Facts, errors: Diagnostics) -> None:
    versions = Versions(tree, facts)
    if not versions.local:
        return
    tree.body = [made for s in tree.body for made in versions.each(s)]
    Refusals(errors).visit(tree)
    used = read_names(tree)
    drop_imports(tree, lambda i: path_of(i) is not None and i.local not in used)
