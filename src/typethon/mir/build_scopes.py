import ast

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.function_names import ASYNC_SOURCE
from typethon.middle.special import ended_types
from typethon.middle.types import BoxFnT, ClassT, IterT, Type
from typethon.mir.body import Drop, Local, Place
from typethon.mir.build_state import BodyBuilder
from typethon.mir.loans import lenders, reached_from, release_order


def keep_scope(b: BodyBuilder, target: ast.expr | None) -> None:
    if isinstance(target, ast.Name) and target.id.startswith(ASYNC_SOURCE):
        b.sources[target.id], b.scope = b.scope, []
    elif isinstance(target, ast.Name) and not b.loops and isinstance(b.prog.types.get(target), IterT):
        b.scope = [local for local in b.scope if ends_with_code(b, b.locals[local].ty)]


def released(b: BodyBuilder, owned: list[Local]) -> list[Local]:
    loops = {local for name, local in b.vars.items() if name.startswith(ASYNC_SOURCE)}.intersection(owned)
    kept = [local for local in owned if local not in loops]
    return [*sorted(loops, reverse=True), *release_order(kept, b.locals, b.blocks)]


def ends_with_code(b: BodyBuilder, t: Type) -> bool:
    parts = list(ended_types(b.prog.classes, t)) if b.finalizing else []
    named = {f"{part.name}.__del__" for part in parts if isinstance(part, ClassT)}
    return not named.isdisjoint(b.prog.funcs) or any(isinstance(part, BoxFnT) for part in parts)


def release_since(b: BodyBuilder, depth: int, made: Local, where: Span) -> None:
    loud = [local for local in b.scope[depth:] if ends_with_code(b, b.locals[local].ty)]
    if not loud:
        return
    lent = lenders(b.locals, b.blocks)
    held = [made, *(place.local for place in b.given.values()), *(t for t in b.scope if t not in loud)]
    kept = {source for local in held for source in reached_from(local, lent)}
    ended = [local for local in loud if local not in kept]
    b.scope = [local for local in b.scope if local not in ended]
    for local in released(b, ended):
        b.push(Drop(Place(local), where))


def shares_source(b: BodyBuilder, one: Local, other: Local) -> bool:
    lent = lenders(b.locals, b.blocks)
    return not reached_from(one, lent).isdisjoint(reached_from(other, lent))


def made_since(b: BodyBuilder, depth: int, made: Local, where: Span) -> Place:
    release_since(b, depth, made, where)
    if b.locals[made].owns_heap:
        b.scope.append(made)
    return Place(made)


def end_statement(b: BodyBuilder, node: ast.AST) -> None:
    after_source = b.sourced.pop(node, None)
    if after_source is not None:
        after_source()
    for local in released(b, b.scope):
        b.push(Drop(Place(local), span_of(node)))
    b.scope = []


def leave_scopes(b: BodyBuilder, depth: int) -> None:
    exits, handling = b.exits, b.handling
    for i in range(len(exits) - 1, -1, -1):
        if exits[i].loops >= depth:
            b.exits, b.handling = exits[:i], handling[: exits[i].handled]
            with b.landing_at(exits[i].landed):
                exits[i].leave()
    b.exits, b.handling = exits, handling


def build_block(b: BodyBuilder, body: list[ast.stmt]) -> None:
    for s in body:
        b.enter.statement(b, s)
