import ast
from collections.abc import Iterable, Iterator

from typethon.diagnostics.errors import Fix, Span, span_of, within
from typethon.middle.types import DictT, Kind, ListT, SetT, Type, components, immutable
from typethon.mir.body import Body, Field, Place
from typethon.mir.conflicts import copy_fix, made_at
from typethon.mir.loans import Loan
from typethon.syntax.call_effects import QUIET_BUILTINS, QUIET_METHODS
from typethon.syntax.expressions import access_path, changes_part, named
from typethon.syntax.statements import assigned_names
from typethon.syntax.walk import walk

COMPREHENSIONS = (ast.ListComp, ast.GeneratorExp, ast.DictComp, ast.SetComp)
Loop = ast.For | ast.ListComp | ast.GeneratorExp | ast.DictComp | ast.SetComp


def loops_around(func: ast.AST, span: Span) -> list[Loop]:
    return [n for n in walk(func) if isinstance(n, Loop) and within(span, span_of(n))]


def looped_over(loop: Loop) -> list[ast.expr]:
    return [part.iter for part in loop.generators] if isinstance(loop, COMPREHENSIONS) else [loop.iter]


def field_of(place: Place) -> str | None:
    return next((step.name for step in place.projection if isinstance(step, Field)), None)


def reads_part(e: ast.expr, field: str, names: set[str]) -> bool:
    path = access_path(e)
    return named(path[0], names) or any(isinstance(n, ast.Attribute) and n.attr == field for n in path)


def second_names(part: ast.AST, field: str) -> set[str]:
    names = set[str]()
    for n in walk(part):
        if isinstance(n, ast.Assign | ast.AnnAssign) and n.value is not None and reads_part(n.value, field, set()):
            names |= set(assigned_names(n))
    return names


def handed_out(n: ast.Call) -> Iterator[ast.expr]:
    if isinstance(n.func, ast.Attribute) and n.func.attr not in QUIET_METHODS:
        yield n.func.value
    if isinstance(n.func, ast.Attribute) or not named(n.func, QUIET_BUILTINS):
        yield from (*n.args, *(k.value for k in n.keywords))


def disturbed(parts: Iterable[ast.AST], field: str) -> bool:
    for part in parts:
        names = second_names(part, field)
        for n in walk(part):
            given = [n] if changes_part(n) else handed_out(n) if isinstance(n, ast.Call) else ()
            if any(reads_part(e, field, names) for e in given):
                return True
    return False


def place_looped_over(body: Body, func: ast.AST, loan: Loan, span: Span) -> tuple[Span, bool] | None:
    holder, made = body.locals[loan.holder], made_at(body, loan.holder)
    if holder.kind is Kind.BORROW:
        made = [span_of(n) for n in walk(func) if named(n, (holder.name or "",)) and isinstance(n.ctx, ast.Load)]
    over = [e for loop in loops_around(func, span) for e in looped_over(loop)]
    if len(made) != 1 or not any(within(made[0], span_of(e)) for e in over):
        return None
    return made[0], any(span_of(e) == made[0] for e in over)


def in_order(held: Type, whole: bool) -> bool:
    return isinstance(held, ListT) or (isinstance(held, DictT) and not whole)


def looped_copy(held: Type, text: str, where: Span, whole: bool) -> Fix | None:
    if whole and isinstance(held, DictT):
        return copy_fix(f"list({text})", where, "loop over a list of the keys")
    if isinstance(held, ListT | DictT | SetT) and all(map(immutable, components(held))):
        return copy_fix(f"{text}.copy()", where, "loop over a copy")
    return None
