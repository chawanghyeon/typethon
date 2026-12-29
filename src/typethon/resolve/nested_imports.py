import ast
import builtins
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from typethon.resolve.project_rename import unused
from typethon.resolve.quiet_files import Import
from typethon.syntax.astutil import placed
from typethon.syntax.import_forms import defined_names
from typethon.syntax.imports import Imported, imported_by, imports_in
from typethon.syntax.names import is_store, names_within
from typethon.syntax.new_nodes import assigning, loaded
from typethon.syntax.scopes import names_held_in, names_inside
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, children, walk

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass
class Raising:
    available: Callable[[Imported], bool]
    in_project: Callable[[Imported], bool]
    quiet: Callable[[Imported], bool]
    is_function: Callable[[Imported], bool]
    changes: Callable[[Imported], bool]


@dataclass
class Raised:
    late: list[Import] = field(default_factory=list)
    renames: dict[str, str] = field(default_factory=dict)
    names: set[str] = field(default_factory=set)
    refused: list[Import] = field(default_factory=list)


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
        self.handed: set[ast.AST] = set()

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
        uses = [n for n in names_within(function) if n.id in names and n not in self.handed]
        if any(i.name == "*" for i in found):
            return False
        if any(n not in held or is_store(n) for n in uses):
            return False
        inside = [self.given.in_project(i) for i in found]
        if any(inside):
            return all(inside) and all(map(self.given.quiet, found)) and node not in tried
        return node not in tried or all(map(self.given.available, found))

    def is_value(self, node: Import, tried: set[ast.AST]) -> bool:
        found = imported_by(node)
        return node not in tried and all(self.given.is_function(i) and self.given.quiet(i) for i in found)

    def raise_from(self, function: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        tried = {n for t in walk(function) if isinstance(t, ast.Try | ast.TryStar) for n in walk(t)}
        blocks = list(blocks_of(function))
        reached = reached_by(blocks)
        for block in blocks:
            for node in [s for s in block if isinstance(s, Import)]:
                after = block[block.index(node) + 1 :]
                movable = self.movable(node, reached[ast.dump(node)], function, tried)
                kept = [i for i in imported_by(node) if self.given.changes(i)]
                names = self.names_for([i for i in imported_by(node) if i not in kept]) if movable else None
                if names is None and not self.is_value(node, tried):
                    continue
                changed = {k: v for k, v in (names or {}).items() if k != v}
                for s in after:
                    Renaming(changed).visit(s)
                at = block.index(node)
                left = self.hand_over(imported_by(node) if names is None else kept)
                block[at : at + 1] = left or [placed(ast.Pass(), node)]
                self.keep(node)

    def hand_over(self, given: list[Imported]) -> list[ast.stmt]:
        left: list[ast.stmt] = []
        for i in given:
            made, local = unused(i.local, self.taken), i.local
            self.found.renames[made] = local
            i.alias.asname = made
            stored = assigning(local, loaded(made, i.statement), i.statement)
            self.handed |= set(stored.targets)
            left.append(stored)
        return left

    def names_for(self, given: list[Imported]) -> dict[str, str] | None:
        found = [(i, self.renamed(i)) for i in given]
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
        own = {i.local for i in imports_in(self.tree)}
        for node in list(walk(self.tree)):
            if isinstance(node, FUNCTIONS):
                self.raise_from(node)
        raised = [*self.moved.values(), *self.found.late]
        self.found.names = {i.local for node in raised for i in imported_by(node)} - own
        functions = [f for f in walk(self.tree) if isinstance(f, FUNCTIONS)]
        left = dict.fromkeys(n for f in functions for n in walk(f) if isinstance(n, Import))
        self.found.refused = [n for n in left if any(map(self.given.in_project, imported_by(n)))]
        at = after_imports(self.tree.body)
        self.tree.body[at:at] = self.moved.values()
        return self.found


def raise_imports(tree: ast.Module, given: Raising) -> Raised:
    nested = any(isinstance(n, Import) for f in walk(tree) if isinstance(f, FUNCTIONS) for n in walk(f))
    return Raiser(tree, given).run() if nested else Raised()
