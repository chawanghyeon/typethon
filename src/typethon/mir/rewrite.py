from collections.abc import Callable
from collections.abc import Set as AbstractSet
from dataclasses import fields, replace
from typing import TypeVar, cast

from typethon.mir.body import Copy, Delete, Deref, Local, Move, Place, Rvalue, Statement, Terminator, node_places

Part = TypeVar("Part")
Node = TypeVar("Node", bound=Statement | Terminator)
Change = Callable[[object], object | None]
Parts = Copy | Move | Rvalue | Statement | Terminator


def rewritten(part: Part, change: Change) -> Part:
    made = change(part)
    if made is not None:
        return cast(Part, made)
    if isinstance(part, tuple):
        return cast(Part, tuple(rewritten(p, change) for p in part))
    if not isinstance(part, Parts):
        return part
    return cast(
        Part, replace(part, **{f.name: rewritten(getattr(part, f.name), change) for f in fields(part) if f.init})
    )


def held_place(place: Place, held: AbstractSet[Local]) -> Place:
    return Place(place.local, (Deref(), *place.projection)) if place.local in held else place


def through(part: Part, held: AbstractSet[Local], shared: bool = False) -> Part:
    def change(p: object) -> object | None:
        if isinstance(p, Place):
            return held_place(p, held)
        return Copy(held_place(p.place, held)) if shared and isinstance(p, Move) and p.place.local in held else None

    return rewritten(part, change)


def reads_through(node: Node, held: AbstractSet[Local], shared: bool = False) -> Node:
    places, target = node_places(node)
    touched = {p.local for p in [*places, *([] if target is None else [target])]}
    if held.isdisjoint(touched) or (shared and isinstance(node, Delete)):
        return node
    return through(node, held, shared)


def renamed(node: Node, names: dict[Local, Local]) -> Node:
    return rewritten(node, lambda p: replace(p, local=names.get(p.local, p.local)) if isinstance(p, Place) else None)


def exchanged(node: Node, old: Move, new: Move) -> Node:
    return rewritten(node, lambda p: (new if p is old else p) if isinstance(p, Move) else None)
