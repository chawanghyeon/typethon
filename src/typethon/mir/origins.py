from collections.abc import Callable, Iterator

from typethon.middle.types import Kind, OptT
from typethon.mir.body import (
    Aggregate,
    Assign,
    Body,
    Local,
    Place,
    Ref,
    Return,
    Statement,
    Terminator,
    successors,
    written,
)

Node = Statement | Terminator
Point = tuple[int, int]


def block_nodes(body: Body, b: int) -> list[Node]:
    return [*body.blocks[b].statements, body.blocks[b].terminator]


def predecessors(body: Body) -> dict[int, list[int]]:
    found: dict[int, list[int]] = {}
    for b, block in enumerate(body.blocks):
        for after in successors(block.terminator):
            found.setdefault(after, []).append(b)
    return found


def writers_before(body: Body, local: Local, at: Point) -> Iterator[Point]:
    before, seen, pending = predecessors(body), set[int](), [at]
    while pending:
        b, end = pending.pop()
        writing = [k for k, node in enumerate(block_nodes(body, b)[:end]) if written(node) == Place(local)]
        if writing:
            yield b, writing[-1]
            continue
        earlier = [p for p in before.get(b, []) if p not in seen]
        seen.update(earlier)
        pending += [(p, len(block_nodes(body, p))) for p in earlier]


def makes_value(body: Body, node: Node, given: list[Local]) -> bool:
    rv = node.rvalue if isinstance(node, Assign) else None
    if isinstance(rv, Ref):
        decl = body.locals[rv.place.local]
        return decl.ref is None and decl.kind is not Kind.GLOBAL and rv.place.local > body.arg_count
    return not given and not (isinstance(rv, Aggregate) and isinstance(rv.ty, OptT))


def may_return_new(body: Body, sources: Callable[[Node], list[Local]], lends: Callable[[Node], bool]) -> bool:
    ends = [b for b, block in enumerate(body.blocks) if isinstance(block.terminator, Return)]
    pending: list[tuple[Local, Point]] = [(0, (b, len(body.blocks[b].statements))) for b in ends]
    seen = set(pending)
    while pending:
        for b, k in writers_before(body, *pending.pop()):
            node = block_nodes(body, b)[k]
            given = sources(node)
            if not lends(node) and makes_value(body, node, given):
                return True
            found = {(local, (b, k)) for local in given} - seen
            seen |= found
            pending += found
    return False
