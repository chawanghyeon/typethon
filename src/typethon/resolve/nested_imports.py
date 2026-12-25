import ast
import builtins
from collections.abc import Callable, Container, Iterator
from dataclasses import dataclass, field

from typethon.resolve.project_rename import unused
from typethon.syntax.astutil import placed
from typethon.syntax.calls import calls_within
from typethon.syntax.expressions import dotted_name, string_literal
from typethon.syntax.import_forms import defined_names
from typethon.syntax.imports import Imported, imported_by, imports_in
from typethon.syntax.names import is_store
from typethon.syntax.scopes import names_held_in, names_inside
from typethon.syntax.statements import after_imports, assigned_target, assigned_value
from typethon.syntax.walk import Transformer, children, walk

Import = ast.Import | ast.ImportFrom
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
PURE_CALLS = {
    *("bool", "bytes", "dict", "float", "frozenset", "int", "len", "list", "range", "set", "sorted", "str", "tuple"),
    *("enumerate", "map", "max", "min", "sum", "zip"),
    *("NewType", "TypeVar", "field"),
}


@dataclass
class Raising:
    available: Callable[[Imported], bool]
    in_project: Callable[[Imported], bool]
    quiet: Callable[[Imported], bool]


@dataclass
class Raised:
    late: list[Import] = field(default_factory=list)
    renames: dict[str, str] = field(default_factory=dict)


def blocks_of(node: ast.AST) -> Iterator[list[ast.stmt]]:
    for name in ("body", "orelse", "finalbody"):
        block = getattr(node, name, None)
        if isinstance(block, list):
            yield block
    for part in children(node):
        if not isinstance(part, (*FUNCTIONS, ast.ClassDef, ast.expr)):
            yield from blocks_of(part)


def reached_by(blocks: list[list[ast.stmt]]) -> dict[str, set[ast.AST]]:
    found: dict[str, set[ast.AST]] = {}
    for block in blocks:
        for i, node in enumerate(block):
            if isinstance(node, Import):
                found.setdefault(ast.dump(node), set()).update(n for s in block[i + 1 :] for n in walk(s))
    return found


def meaning(i: Imported) -> tuple[bool, int, str]:
    return i.whole, i.level, i.bound


class Renaming(Transformer):
    def __init__(self, names: dict[str, str]) -> None:
        self.names = names

    def visit_Name(self, node: ast.Name) -> ast.Name:
        node.id = self.names.get(node.id, node.id)
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> ast.AST:
        hidden = names_held_in(node)
        return Renaming({k: v for k, v in self.names.items() if k not in hidden}).generic_visit(node)

    visit_AsyncFunctionDef = visit_Lambda = visit_FunctionDef


class Raiser:
    def __init__(self, tree: ast.Module, given: Raising) -> None:
        self.tree = tree
        self.given = given
        self.tops = {i.local: meaning(i) for i in imports_in(tree)}
        self.bound = defined_names(tree) | names_inside(tree)
        self.taken = {n.id for n in walk(tree) if isinstance(n, ast.Name)} | self.bound | self.tops.keys()
        self.moved: dict[str, ast.stmt] = {}
        self.found = Raised()

    def renamed(self, i: Imported) -> str | None:
        known = self.tops.setdefault(i.local, meaning(i))
        if known == meaning(i) and i.local not in self.bound and not hasattr(builtins, i.local):
            return i.local
        if i.whole and i.path != i.local:
            return None
        made = unused(i.local, self.taken)
        self.found.renames[made] = i.local
        return made

    def movable(self, node: Import, held: set[ast.AST], function: ast.AST, tried: set[ast.AST]) -> bool:
        found = imported_by(node)
        names = {i.local for i in found}
        uses = [n for n in walk(function) if isinstance(n, ast.Name) and n.id in names]
        if any(n not in held or is_store(n) for n in uses) or any(i.name == "*" for i in found):
            return False
        inside = [self.given.in_project(i) for i in found]
        if any(inside):
            return all(inside) and all(map(self.given.quiet, found)) and node not in tried
        return node not in tried or all(map(self.given.available, found))

    def raise_from(self, function: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        tried = {n for t in walk(function) if isinstance(t, ast.Try | ast.TryStar) for n in walk(t)}
        blocks = list(blocks_of(function))
        reached = reached_by(blocks)
        for block in blocks:
            for node in [s for s in block if isinstance(s, Import)]:
                after = block[block.index(node) + 1 :]
                movable = self.movable(node, reached[ast.dump(node)], function, tried)
                names = self.names_for(node) if movable else None
                if names is None:
                    continue
                for s in after:
                    Renaming({k: v for k, v in names.items() if k != v}).visit(s)
                block[block.index(node)] = placed(ast.Pass(), node)
                self.keep(node)

    def names_for(self, node: Import) -> dict[str, str] | None:
        found = [(i, self.renamed(i)) for i in imported_by(node)]
        names: dict[str, str] = {}
        for i, made in found:
            if made is None:
                return None
            names[i.local] = made
        for i, made in found:
            i.alias.asname = i.alias.asname if made == i.local else made
        return names

    def keep(self, node: Import) -> None:
        if self.given.in_project(imported_by(node)[0]):
            self.found.late.append(node)
        else:
            self.moved.setdefault(ast.dump(node), node)

    def run(self) -> Raised:
        for node in list(walk(self.tree)):
            if isinstance(node, FUNCTIONS):
                self.raise_from(node)
        at = after_imports(self.tree.body)
        self.tree.body[at:at] = self.moved.values()
        return self.found


def raise_imports(tree: ast.Module, given: Raising) -> Raised:
    nested = any(isinstance(n, Import) for f in walk(tree) if isinstance(f, FUNCTIONS) for n in walk(f))
    return Raiser(tree, given).run() if nested else Raised()


def text_calls(body: list[ast.stmt]) -> set[str]:
    given = [(assigned_target(s), s.value) for s in body if isinstance(s, ast.Assign)]
    names = [t.id for t, value in given if isinstance(t, ast.Name) and string_literal(value) is not None]
    return {f"{name}.{method}" for name in names for method in dir(str)}


def is_quiet(node: ast.stmt, pure: Container[str], imports: Callable[[Import], bool]) -> bool:
    if isinstance(node, Import):
        return imports(node)
    if isinstance(node, ast.ClassDef | ast.If):
        parts = [*node.body, *(node.orelse if isinstance(node, ast.If) else [])]
        return all(is_quiet(s, pure, imports) for s in parts)
    if isinstance(node, ast.Assign | ast.AnnAssign):
        value = assigned_value(node)
        return value is None or all((dotted_name(c.func) or "") in pure for c in calls_within(value))
    return isinstance(node, (*FUNCTIONS, ast.Pass)) or (
        isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    )
