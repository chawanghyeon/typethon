import ast
from collections.abc import Collection
from dataclasses import dataclass

from typethon.diagnostics.errors import Applicability, Edit, Fix, Span
from typethon.diagnostics.private_names import written_tree
from typethon.syntax.astutil import source_text
from typethon.syntax.call_effects import Effects
from typethon.syntax.names import names_within, stored_attributes
from typethon.syntax.rebinding import Position, end, function_path, start
from typethon.syntax.statements import assigned_target, assigned_value
from typethon.syntax.walk import walk

FAILING = (ast.Div, ast.FloorDiv, ast.Mod, ast.Pow, ast.LShift, ast.RShift)


@dataclass(frozen=True)
class Later:
    stmt: ast.stmt
    value: ast.expr
    field: str


def set_later(stmt: ast.stmt, receiver: str, names: Collection[str]) -> Later | None:
    target = assigned_target(stmt) if isinstance(stmt, ast.Assign | ast.AnnAssign) else None
    value = assigned_value(stmt)
    if not isinstance(target, ast.Attribute) or value is None or target.attr not in names:
        return None
    held = isinstance(target.value, ast.Name) and target.value.id == receiver
    return Later(stmt, value, target.attr) if held else None


def begins_line(stmt: ast.stmt, lines: list[str]) -> bool:
    return not lines[stmt.lineno - 1].encode()[: stmt.col_offset].strip()


def stands_alone(stmt: ast.stmt, block: list[ast.stmt], lines: list[str]) -> bool:
    first, last = stmt.lineno, stmt.end_lineno or stmt.lineno
    apart = all(s is stmt or (s.end_lineno or s.lineno) < first or s.lineno > last for s in block)
    return apart and begins_line(stmt, lines)


def stored_elsewhere(tree: ast.Module, method: ast.AST, field: str) -> bool:
    own = {n for n in stored_attributes(method) if n.attr == field}
    return any(n.attr == field and n not in own for n in stored_attributes(tree))


def between(left: ast.expr, right: ast.expr, file: int | None) -> Span:
    return Span(*end(left), *start(right), file)


def changed_between(effects: Effects, rest: list[ast.stmt], found: list[Later]) -> bool:
    moved = {later.stmt for later in found}
    kept = [(s, later) for later in found for s in rest[: rest.index(later.stmt)] if s not in moved]
    return any(effects.may_change([s], later.value) for s, later in kept)


def may_raise(value: ast.expr) -> bool:
    asked = (ast.Call, ast.Await, ast.Subscript)
    return any(isinstance(n, asked) or (isinstance(n, ast.BinOp) and isinstance(n.op, FAILING)) for n in walk(value))


def fields_first(source: str, place: Position, names: Collection[str], file: int | None) -> Fix | None:
    tree = written_tree(source)
    path = function_path(tree, place)
    if len(path) != 1 or not isinstance(path[0].parent, ast.FunctionDef) or not path[0].parent.args.args:
        return None
    method, block, at = path[0].parent, path[0].block, path[0].index
    receiver, rest, lines = method.args.args[0].arg, block[at:], source.split("\n")
    found = [later for s in rest[1:] if (later := set_later(s, receiver, names)) is not None]
    bound = {receiver} | {n.id for s in rest for n in names_within(s) if isinstance(n.ctx, ast.Store)}
    fixed = all(not bound & {n.id for n in names_within(later.value)} for later in found)
    alone = begins_line(rest[0], lines) and all(stands_alone(later.stmt, block, lines) for later in found)
    if {later.field for later in found} != {*names} or len(found) != len({*names}) or not fixed or not alone:
        return None
    if changed_between(Effects(tree, method), rest, found):
        return None
    first, edits, moved = rest[0].lineno, list[Edit](), list[str]()
    for later in found:
        head, tail = later.stmt.lineno, later.stmt.end_lineno or later.stmt.lineno
        moved += lines[head - 1 : tail]
        if not stored_elsewhere(tree, method, later.field):
            edits.append(Edit(Span(head, 0, tail + 1, 0, file), ""))
        elif isinstance(later.stmt, ast.AnnAssign):
            edits.append(Edit(between(later.stmt.target, later.value, file), " = "))
    early = [f"`{source_text(later.value)}`" for later in found if may_raise(later.value)]
    text = "".join(f"{line}\n" for line in moved)
    shown = ", ".join(f"`self.{later.field}`" for later in found)
    kind = Applicability.UNSAFE if early else Applicability.SAFE
    told = f"; this runs, and may raise, first: {', '.join(early)}" if early else ""
    return Fix(f"assign {shown} before it{told}", kind, (Edit(Span(first, 0, first, 0, file), text), *edits))
