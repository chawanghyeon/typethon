import ast
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from typethon.middle.types import (
    DictT,
    EitherT,
    ListT,
    LitT,
    NewT,
    SetT,
    TupleT,
    Type,
    fits,
    joined_literal,
    members_of,
    plain,
    refinements,
    required_type,
)
from typethon.syntax.expressions import display_items, leaves


@dataclass(frozen=True)
class Given:
    value: ast.expr
    got: Type
    written: bool
    bind: Callable[[dict[str, Type]], None]


def joined(held: Type, got: Type) -> Type:
    if fits(got, held):
        return held
    if fits(held, got):
        return got
    return joined_literal(held, got) if isinstance(held, LitT) and isinstance(got, LitT) else plain(held)


def is_written(e: ast.expr) -> bool:
    if isinstance(e, ast.IfExp):
        return any(map(is_written, leaves(e)))
    items = [*e.keys, *e.values] if isinstance(e, ast.Dict) else display_items(e)
    return isinstance(e, ast.Constant) or any(item is not None and is_written(item) for item in items)


def takes(t: Type, value: object) -> bool:
    if isinstance(t, LitT):
        return value in t.values
    return value is None or isinstance(t, EitherT) or not isinstance(t, NewT)


def readings(t: Type, e: ast.expr) -> list[list[tuple[Type, ast.expr]]]:
    if isinstance(e, ast.Dict):
        keys = [key for key in e.keys if key is not None]
        if isinstance(t, DictT):
            return [[*((t.key, key) for key in keys), *((t.value, value) for value in e.values)]]
        return [[(t, key) for key in keys], [(t, value) for value in e.values]]
    items = display_items(e)
    if isinstance(t, TupleT) and len(t.elems) == len(items):
        return [list(zip(t.elems, items, strict=True))]
    if isinstance(t, ListT | SetT):
        return [[(t.elem, item) for item in items]]
    return [[(t, item)] for item in items] if isinstance(e, ast.Tuple) else [[(t, item) for item in items]]


def admits(types: Mapping[ast.expr, Type], t: Type, e: ast.expr) -> bool:
    if isinstance(e, ast.IfExp):
        return all(admits(types, t, leaf) for leaf in leaves(e))
    inner = required_type(t)
    if isinstance(e, ast.Constant):
        return any(takes(member, e.value) for member in members_of(inner))
    if not is_written(e):
        return e not in types or fits(types[e], inner)
    return any(all(admits(types, part, item) for part, item in reading) for reading in readings(inner, e))


def settle(types: Mapping[ast.expr, Type], given: list[Given], bound: dict[str, Type]) -> None:
    if not any(refinements(g.got) for g in given):
        return
    settled: dict[str, Type] = {}
    for g in given:
        if not g.written:
            g.bind(settled)
    for g in given:
        alone: dict[str, Type] = {}
        if g.written:
            g.bind(alone)
        if any(name in settled and not admits(types, settled[name], g.value) for name in alone):
            g.bind(settled)
    bound.update(settled)
