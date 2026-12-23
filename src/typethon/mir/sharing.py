from collections.abc import Set as AbstractSet
from dataclasses import fields, replace
from typing import TypeVar, cast

from typethon.middle.program import FIELD_LOCAL, INIT, KEY_LOCAL
from typethon.middle.types import Kind, immutable, is_copy
from typethon.mir.body import (
    Assign,
    BasicBlock,
    Body,
    Copy,
    Delete,
    Deref,
    Drop,
    Local,
    LocalDecl,
    Move,
    Operand,
    Place,
    Ref,
    RefKind,
    Rvalue,
    Statement,
    Terminator,
    Use,
    lent_to_change,
    node_places,
    written,
)

Node = TypeVar("Node", bound=Statement | Terminator)
Parts = Copy | Move | Rvalue | Statement | Terminator


def given(node: Statement | Terminator) -> Operand | None:
    whole = isinstance(node, Assign) and not node.place.projection and isinstance(node.rvalue, Use)
    return node.rvalue.operand if whole else None


def copied_place(body: Body, statements: list[Statement], k: int) -> Place | None:
    node, source = statements[k], given(statements[k])
    if isinstance(source, Move) and k >= 2 and body.locals[source.place.local].kind is Kind.TEMP:
        made, dropped = statements[k - 2 : k]
        passed = isinstance(dropped, Drop) and dropped.place == written(node) and written(made) == source.place
        source = given(made) if passed else None
    if not isinstance(source, Copy) or body.locals[source.place.local].kind is Kind.GLOBAL:
        return None
    return source.place


def copied_locals(body: Body) -> set[Local]:
    if body.name == INIT:
        return set()
    named = {i for i, decl in enumerate(body.locals) if i > body.arg_count and holds_copies(decl)}
    if not named:
        return named
    found, refused = set[Local](), lent_to_change(body.blocks)
    for block in body.blocks:
        for k, node in enumerate(block.statements):
            target = None if isinstance(node, Drop | Delete) else written(node)
            if target is not None and target.local in named:
                (refused if copied_place(body, block.statements, k) is None else found).add(target.local)
        target = written(block.terminator)
        refused |= set() if target is None else {target.local}
    return found - refused


def holds_copies(decl: LocalDecl) -> bool:
    plain = decl.kind is Kind.LOCAL and decl.ref is None and immutable(decl.ty) and not is_copy(decl.ty)
    return plain and bool(decl.name) and not (decl.name or "").startswith((FIELD_LOCAL, KEY_LOCAL))


def through(part: object, held: AbstractSet[Local]) -> object:
    if isinstance(part, Place):
        return Place(part.local, (Deref(), *part.projection)) if part.local in held else part
    if isinstance(part, tuple):
        return tuple(through(p, held) for p in part)
    if not isinstance(part, Parts):
        return part
    if isinstance(part, Move) and part.place.local in held:
        return Copy(cast(Place, through(part.place, held)))
    return replace(part, **{f.name: through(getattr(part, f.name), held) for f in fields(part) if f.init})


def reads_through(node: Node, held: AbstractSet[Local]) -> Node:
    places, target = node_places(node)
    if held.isdisjoint(p.local for p in [*places, *([] if target is None else [target])]) or isinstance(node, Delete):
        return node
    return cast(Node, through(node, held))


def lending(body: Body, owned: list[Statement], held: AbstractSet[Local]) -> list[Statement]:
    out: list[Statement] = []
    for k, node in enumerate(owned):
        if isinstance(node, Drop) and node.place.local in held:
            continue
        target = written(node)
        if isinstance(node, Assign) and target is not None and target.local in held:
            source = copied_place(body, owned, k)
            assert source is not None
            if isinstance(given(node), Move):
                out.pop()
            out.append(Assign(target, Ref(cast(Place, through(source, held)), RefKind.SHARED), node.span))
        else:
            out.append(reads_through(node, held))
    return out


class SharedValues:
    def __init__(self, body: Body) -> None:
        self.body = body
        self.owned = [BasicBlock(b.statements, b.terminator) for b in body.blocks]
        self.held = copied_locals(body)
        self.decls = {local: body.locals[local] for local in self.held}
        self.share()

    def share(self) -> None:
        for local, decl in self.decls.items():
            lent = replace(decl, kind=Kind.BORROW, ref=RefKind.SHARED)
            self.body.locals[local] = lent if local in self.held else decl
        for block, owned in zip(self.body.blocks, self.owned, strict=True) if self.decls else []:
            block.statements = lending(self.body, owned.statements, self.held)
            block.terminator = reads_through(owned.terminator, self.held)

    def copy(self, locals_of: AbstractSet[Local]) -> None:
        self.held -= locals_of
        self.share()
