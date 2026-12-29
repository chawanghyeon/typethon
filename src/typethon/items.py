import ast
from collections.abc import Sequence
from dataclasses import dataclass

from typethon.cuts import Cutter, covered, cut_item, held_parts, needed_parts
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import FILE_START, Diagnostic, Diagnostics, Span, StartOver
from typethon.syntax.astutil import is_shared
from typethon.syntax.calls import called_name, method_call
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import string_literal
from typethon.syntax.imports import imported_by
from typethon.syntax.names import identifiers, plain_names, read_names
from typethon.syntax.scopes import bound_names
from typethon.syntax.statements import assigned_value, stored_places
from typethon.syntax.walk import walk
from typethon.validate.annotation_names import annotations
from typethon.validate.entry_guard import is_main_guard
from typethon.validate.exports import declares_exports

WEB_OBJECTS = {"FastAPI", "APIRouter"}
Key = tuple[Code, str, Span]


@dataclass(frozen=True)
class Item:
    first: int
    last: int
    file: int | None
    defines: frozenset[str]
    mentions: frozenset[str]
    kept: bool
    web: bool
    binds: bool
    imports: bool
    held: tuple[Span, ...]
    needs: frozenset[str]

    def spans(self, line: int, file: int | None) -> bool:
        return file == self.file and self.first <= line <= self.last

    def holds(self, d: Diagnostic) -> bool:
        return self.spans(d.span.line, d.span.file)

    def lost_with(self, span: Span) -> bool:
        return not any(covered(span, part) for part in self.held)


def targets_of(node: ast.stmt) -> list[ast.expr]:
    return node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []


def defined_by(node: ast.stmt) -> set[str]:
    if defines(node):
        return {node.name}
    if isinstance(node, ast.Import | ast.ImportFrom):
        return {i.local for i in imported_by(node)}
    return set(plain_names(stored_places(targets_of(node))))


def tokens(nodes: list[ast.expr]) -> set[str]:
    texts = [string_literal(n) for e in nodes for n in walk(e) if isinstance(n, ast.expr)]
    return {token for text in texts if text is not None for token in identifiers(text)}


def mentioned_by(node: ast.stmt) -> set[str]:
    listed = [node.value] if isinstance(node, ast.Assign | ast.AnnAssign) and declares_exports(node) else []
    return read_names(node) | tokens([*annotations(node), *(e for e in listed if e is not None)])


def free_names(node: ast.stmt) -> set[str]:
    return mentioned_by(node) - bound_names(node)


def makes_web_object(node: ast.stmt) -> bool:
    value = assigned_value(node)
    called_on = None if value is None else method_call(value)
    name = called_on[1].attr if called_on is not None else called_name(value) if value is not None else None
    return name in WEB_OBJECTS


def item_of(node: ast.stmt, imported: set[str]) -> Item:
    first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
    future = isinstance(node, ast.ImportFrom) and node.module == "__future__"
    web = makes_web_object(node)
    needed = needed_parts(node, imported)
    return Item(
        first,
        node.end_lineno or node.lineno,
        getattr(node, "file", None),
        frozenset(defined_by(node)),
        frozenset(mentioned_by(node)),
        is_main_guard(node) or future or web,
        web,
        isinstance(node, ast.Import | ast.ImportFrom | ast.Assign | ast.AnnAssign),
        isinstance(node, ast.Import | ast.ImportFrom),
        tuple(held_parts(node, imported)),
        frozenset(name for part in needed for name in read_names(part) | tokens(annotations(part))),
    )


def key_of(d: Diagnostic) -> Key:
    return d.code, d.message, d.span


def edited(d: Diagnostic) -> bool:
    return d.fix is not None and bool(d.fix.edits)


def writes_type(d: Diagnostic) -> bool:
    return d.code is Code.MISSING_ANNOTATION and edited(d)


class Items:
    def __init__(self, tree: ast.Module, errors: Diagnostics) -> None:
        imports = [node for node in tree.body if isinstance(node, ast.Import | ast.ImportFrom)]
        self.imported = set().union(*map(defined_by, imports))
        self.items = [item_of(node, self.imported) for node in tree.body]
        self.errors = errors
        self.dropped: set[int] = set()
        self.known: set[Key] = set()
        self.lost: set[str] = set()
        self.wounds: list[Span] = []
        self.stopped: list[Span] = []
        self.cutting = True

    def owner(self, d: Diagnostic) -> int | None:
        if d.span == FILE_START:
            return None
        for i, item in enumerate(self.items):
            if item.holds(d):
                return None if item.kept else i
        return None

    def stands_apart(self, d: Diagnostic) -> bool:
        apart = d.span in self.errors.mended or all(self.errors.woven and i.kept for i in self.items if i.holds(d))
        return d.span != FILE_START and apart

    def keep_bodies(self) -> None:
        self.cutting = False

    def failures(self) -> int:
        return len(self.dropped) + len(self.wounds) + len(self.stopped)

    def silences(self, d: Diagnostic) -> bool:
        return bool(self.dropped) and self.owner(d) in self.dropped

    def follow_ups(self, found: list[Diagnostic]) -> list[Diagnostic]:
        gone = self.gone(self.dropped)
        said = {name for i in self.dropped for name in self.items[i].mentions}
        webs = [item for item in self.items if item.web and (item.mentions & gone or item.defines & said)]
        owners = {self.owner(d) for d in found}
        lost = self.defined({i for i in owners if i is not None and self.items[i].binds})
        missing = self.lost_imports(owners)
        return [
            d
            for d in found
            if (any(item.holds(d) for item in webs) and not writes_type(d))
            or self.repeats(d, lost)
            or self.follows_import(d, missing)
        ]

    def lost_imports(self, owners: set[int | None]) -> set[str]:
        failed = {i for i in owners if i is not None and self.items[i].imports}
        return self.gone(self.closure(failed))

    def follows_import(self, d: Diagnostic, missing: set[str]) -> bool:
        owner = self.owner(d)
        imports = owner is not None and self.items[owner].imports
        if d.code is not Code.UNRESOLVED_REFERENCE or imports or edited(d):
            return False
        return any(not missing.isdisjoint(identifiers(quoted)) for quoted in d.message.split("`")[1:2])

    def repeats(self, d: Diagnostic, lost: set[str]) -> bool:
        owner = self.owner(d)
        apart = owner is None or self.items[owner].binds or edited(d)
        return not apart and not lost.isdisjoint(self.errors.words_on(d.span))

    def forget_follow_ups(self) -> None:
        self.errors.forget(self.follow_ups(self.errors.localized()))

    def drop_failed(self) -> None:
        errors = self.errors
        named = {i for i, item in enumerate(self.items) if item.defines and item.defines <= errors.refused}
        if named <= self.dropped and all(key_of(d) in self.known for d in errors.found):
            return
        new = [errors.outside_library(d) for d in errors.found if key_of(d) not in self.known]
        found = [d for d in new if not self.stands_apart(d)]
        self.known |= {key_of(d) for d in new if d not in found}
        self.forget_follow_ups()
        if not found and new:
            return
        owners = {self.owner(d) for d in found}
        if None in owners or (owners | named) <= self.dropped:
            raise errors.failure()
        lost = {self.owner(d) for d in found if self.loses(d)}
        held = [d.span for d in found if not self.loses(d)]
        self.wounds += [span for span in held if span not in errors.stopped]
        self.stopped += [span for span in held if span in errors.stopped]
        self.dropped = self.closure(self.dropped | named | {i for i in lost if i is not None})
        self.known = {key_of(d) for d in errors.found}
        errors.gone = self.gone(self.dropped)
        if errors.woven:
            raise StartOver

    def loses(self, d: Diagnostic) -> bool:
        owner = self.owner(d)
        if owner is None or self.items[owner].lost_with(d.span):
            return True
        if self.errors.woven:
            return True
        return not self.cutting and d.span not in self.errors.bodies

    def dependents(self, names: set[str], beside: set[int]) -> set[int]:
        return {i for i, item in enumerate(self.items) if i not in beside and item.needs & names and not item.kept}

    def users_of(self, names: set[str], beside: set[int]) -> list[int]:
        return [i for i, item in enumerate(self.items) if i not in beside and item.mentions & names]

    def gone(self, dropped: set[int]) -> set[str]:
        alive = set().union(*(item.defines for i, item in enumerate(self.items) if i not in dropped))
        return self.defined(dropped) - alive - self.errors.standing

    def defined(self, items: set[int]) -> set[str]:
        return {name for i in items for name in self.items[i].defines}

    def closure(self, dropped: set[int]) -> set[int]:
        while True:
            gone = self.gone(dropped)
            users = self.dependents(gone, dropped)
            if not users:
                return dropped
            dropped = dropped | users

    def homes(self, node: ast.stmt) -> set[int]:
        file = getattr(node, "file", None)
        return {i for i, item in enumerate(self.items) if item.spans(node.lineno, file)}

    def written(self, node: ast.stmt) -> set[int]:
        own = defined_by(node)
        return set() if is_shared(node) else {i for i in self.homes(node) if own <= self.items[i].defines}

    def is_kept(self, node: ast.stmt) -> bool:
        library = not self.homes(node) and not is_shared(node)
        return library or any(self.items[i].kept for i in self.written(node))

    def failed(self, node: ast.stmt) -> bool:
        written, homes = self.written(node), self.homes(node)
        if not written and (is_shared(node) or any(self.items[i].imports for i in homes)):
            return False
        found = written or homes
        return bool(found) and found <= self.dropped

    def lost_in_libraries(self) -> set[str]:
        return self.lost | self.gone({i for i in self.dropped if not self.items[i].imports})

    def users_among(self, nodes: list[ast.stmt]) -> list[ast.stmt]:
        lost = self.lost_in_libraries()
        return [
            node
            for node in nodes
            if free_names(node) & (self.lost if self.written(node) else lost) and not self.is_kept(node)
        ]

    def rest(self, nodes: Sequence[ast.stmt]) -> list[ast.stmt]:
        self.lost, self.cutting = set(), True
        return self.survivors(nodes)

    def remove(self, failed: set[ast.stmt]) -> None:
        self.lost |= {name for node in failed if not self.written(node) for name in defined_by(node)}
        self.dropped = self.closure(self.dropped.union(*map(self.written, failed)))
        self.errors.gone = self.lost | self.gone(self.dropped)

    def cut(self, nodes: list[ast.stmt]) -> set[ast.stmt]:
        if not self.cutting:
            return set()
        program = {node for node in nodes if self.written(node)}
        gone = {True: self.lost | self.gone(self.dropped), False: self.lost_in_libraries()}
        cutters = {own: Cutter(self.imported, self.wounds, self.stopped, names) for own, names in gone.items()}
        failed = {node for node in nodes if not self.is_kept(node) and not cut_item(cutters[node in program], node)}
        self.errors.members |= cutters[True].members | cutters[False].members
        return failed

    def survivors(self, nodes: Sequence[ast.stmt]) -> list[ast.stmt]:
        left = list(nodes)
        while self.failures():
            failed = {node for node in left if self.failed(node)} or set(self.users_among(left)) or self.cut(left)
            if not failed:
                break
            self.remove(failed)
            left = [node for node in left if node not in failed]
        return left
