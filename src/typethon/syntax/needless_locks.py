import ast
from dataclasses import replace
from difflib import SequenceMatcher

from typethon.diagnostics.errors import Edit, Span, deleted_lines, laid_out, replaced, source_lines, span_of
from typethon.syntax.astutil import source_text
from typethon.syntax.branches import Branches, joined, last_line
from typethon.syntax.imports import imported_by, imports_in
from typethon.syntax.names import identifiers
from typethon.syntax.rebinding import blocks
from typethon.syntax.walk import walk

THREADING = "threading"
LOCKS = ("Lock", "RLock")


def lock_names(tree: ast.Module) -> set[str]:
    found = imports_in(tree)
    whole = {f"{i.local}.{name}" for i in found if i.whole and i.module == THREADING for name in LOCKS}
    return whole | {i.local for i in found if not i.whole and i.module == THREADING and i.name in LOCKS}


def imports_threading(node: ast.stmt) -> bool:
    return isinstance(node, ast.Import | ast.ImportFrom) and any(i.module == THREADING for i in imported_by(node))


def imports_locks_only(node: ast.stmt) -> bool:
    if not isinstance(node, ast.Import | ast.ImportFrom):
        return True
    return all(i.module == THREADING and (i.whole or i.name in LOCKS) for i in imported_by(node))


def is_lock(e: ast.expr | None, locks: set[str]) -> bool:
    if not isinstance(e, ast.Call):
        return False
    made = [k.value for k in e.keywords if k.arg == "default_factory"] or [e.func]
    return not e.args and source_text(made[0]) in locks


def holder(node: ast.AST, locks: set[str]) -> ast.expr | None:
    if isinstance(node, ast.AnnAssign) and (is_lock(node.value, locks) or source_text(node.annotation) in locks):
        return node.target
    if isinstance(node, ast.Assign) and is_lock(node.value, locks) and len(node.targets) == 1:
        return node.targets[0]
    return None


def last_name(e: ast.AST) -> str | None:
    return e.attr if isinstance(e, ast.Attribute) else e.id if isinstance(e, ast.Name) else None


class Locked:
    def __init__(self, tree: ast.Module) -> None:
        self.tree, self.locks = tree, lock_names(tree)
        statements = [n for n in walk(tree) if isinstance(n, ast.stmt)]
        made = [n for n in statements if holder(n, self.locks) is not None]
        self.held = {last_name(target) for n in made if (target := holder(n, self.locks)) is not None}
        self.made = [n for n in statements if n in made or self.hands_on(n)]
        self.blocks = [n for n in statements if isinstance(n, ast.With) and any(map(self.taken, n.items))]
        self.items = [i for w in self.blocks for i in w.items if self.taken(i)]

    def hands_on(self, node: ast.stmt) -> bool:
        parts = [*node.targets, node.value] if isinstance(node, ast.Assign) else []
        return len(parts) == 2 and all(isinstance(e, ast.Attribute) and e.attr in self.held for e in parts)

    def taken(self, item: ast.withitem) -> bool:
        return item.optional_vars is None and last_name(item.context_expr) in self.held

    def only_locks(self) -> bool:
        gone = {n for s in self.made for n in walk(s)} | {n for i in self.items for n in walk(i)}
        gone |= {n for s in self.tree.body if imports_threading(s) for n in walk(s)}
        named = {*self.held, *(name.partition(".")[0] for name in self.locks)}
        imports = [s for s in self.tree.body if imports_threading(s)]
        if not self.made or not imports or None in self.held or not all(map(imports_locks_only, imports)):
            return False
        return not any(last_name(n) in named for n in walk(self.tree) if n not in gone)

    def seen_in(self, texts: list[str]) -> bool:
        shared = {name for name in self.held if name is not None and not name.startswith("_")}
        return any(not shared.isdisjoint(identifiers(text)) for text in texts)


def spliced(lines: list[str], edit: Edit) -> list[str]:
    rows, span = [*(line.encode() for line in lines), b""], edit.span
    row = rows[span.line - 1][: span.col] + edit.content.encode() + rows[span.end_line - 1][span.end_col :]
    return [left.decode() for left in [*rows[: span.line - 1], row, *rows[span.end_line :]][:-1]]


def without_item(lines: list[str], block: ast.With, gone: ast.withitem) -> list[str] | None:
    at = block.items.index(gone)
    after = [i.context_expr for i in block.items[at + 1 :]]
    before = block.items[at - 1]
    first = position(gone.context_expr) if after else position_after(before.optional_vars or before.context_expr)
    last = position(after[0]) if after else position_after(gone.context_expr)
    left = spliced(lines, Edit(Span(*first, *last), ""))
    try:
        ast.parse(joined(left))
    except SyntaxError:
        return None
    return left


def position(e: ast.expr) -> tuple[int, int]:
    return e.lineno, e.col_offset


def position_after(e: ast.expr) -> tuple[int, int]:
    return e.end_lineno or e.lineno, e.end_col_offset or e.col_offset


def without_gap(lines: list[str], at: int) -> list[str]:
    while 0 < at < len(lines) and not lines[at - 1].strip() and not lines[at].strip():
        lines = [*lines[:at], *lines[at + 1 :]]
    return lines


def without_first(lines: list[str]) -> list[str] | None:
    tree = ast.parse(joined(lines))
    locked = Locked(tree)
    if locked.blocks:
        block = locked.blocks[0]
        if not all(map(locked.taken, block.items)):
            return without_item(lines, block, locked.items[0])
        text = Branches(lines, block, False).moved_out(block.body)
        return (
            None if text is None else [*lines[: block.lineno - 1], *text.split("\n")[:-1], *lines[last_line(block) :]]
        )
    gone = next((s for s in [*locked.made, *tree.body] if s in locked.made or imports_threading(s)), None)
    if gone is None:
        return lines
    alone = any(len(block) == 1 and block[0] is gone for n in walk(tree) for block in blocks(n))
    edit = replaced(gone, "pass") if alone else laid_out(deleted_lines(gone), joined(lines))
    return None if edit is None else without_gap(spliced(lines, edit), gone.lineno - 1)


def shared_start(old: str, new: str) -> int:
    differs = (i for i, (a, b) in enumerate(zip(old, new, strict=False)) if a != b)
    return next(differs, min(len(old), len(new)))


def changed_part(row: int, old: str, new: str) -> Edit:
    tail = shared_start(old[::-1], new[::-1])
    left, given = old[: len(old) - tail], new[: len(new) - tail]
    head = shared_start(left, given)
    first, last = len(left[:head].encode()), len(left.encode())
    return Edit(Span(row, first, row, last), given[head:])


def changed_lines(old: list[str], new: list[str], file: int | None) -> tuple[Edit, ...]:
    edits: list[Edit] = []
    for step, i, last, k, end in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if step == "replace" and last - i == end - k:
            edits += [changed_part(at + 1, old[at], new[k + at - i]) for at in range(i, last)]
        elif step != "equal":
            edits.append(Edit(Span(i + 1, 0, last + 1, 0), joined(new[k:end])))
    return tuple(replace(edit, span=replace(edit.span, file=file)) for edit in edits)


def locks_taken(source: str, file: int | None) -> set[Span]:
    return {replace(span_of(i.context_expr), file=file) for i in Locked(ast.parse(source)).items}


def without_locks(source: str, others: list[str], file: int | None) -> tuple[Edit, ...]:
    lines, locked = source_lines(source.removesuffix("\n")), Locked(ast.parse(source))
    if not locked.only_locks() or locked.seen_in(others):
        return ()
    old, new = lines, without_first(lines)
    while new is not None and new != old:
        old, new = new, without_first(new)
    return () if new is None else changed_lines(lines, new, file)
