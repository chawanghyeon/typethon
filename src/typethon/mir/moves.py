from dataclasses import dataclass, field, replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Fix, Note, Span
from typethon.middle.types import Fields, Kind, Type, copy_call
from typethon.mir.body import (
    Assign,
    Await,
    BlockId,
    Body,
    Call,
    Delete,
    Local,
    Move,
    Operand,
    Place,
    Statement,
    Terminator,
    Yield,
    moves_part,
    moves_whole,
    node_operands,
    place_type,
)
from typethon.mir.conflicts import copy_fix
from typethon.mir.dataflow import join_reached
from typethon.mir.loans import nested, place_text
from typethon.syntax.astutil import source_text


@dataclass(frozen=True)
class Reason:
    code: Code
    text: str
    notes: tuple[Note, ...] = ()
    fix: Fix | None = None


UNASSIGNED = Reason(Code.UNBOUND_VARIABLE, "is used before it is assigned")


@dataclass(frozen=True)
class Unset:
    unassigned: int
    moved: dict[Local, Reason]
    parts: dict[Place, Reason] = field(default_factory=dict)

    def reason(self, local: Local) -> Reason | None:
        return self.moved.get(local) or (UNASSIGNED if self.unassigned >> local & 1 else None)


Uninit = Unset | None


def merged_unset(a: Unset, b: Unset) -> Unset:
    known = a.unassigned | sum(1 << local for local in a.moved)
    moved = {**{k: v for k, v in b.moved.items() if not known >> k & 1}, **a.moved}
    return Unset(a.unassigned | (b.unassigned & ~known), moved, {**b.parts, **a.parts})


TRACKED_UNINIT = (Kind.LOCAL, Kind.LOOP, Kind.BORROW, Kind.VIEW, Kind.GATHER)
DELETED_BY_EXCEPT = "is used after CPython deleted it on leaving the `except` block"


MOVING = (Assign, Call, Await, Yield)


def moved_reason(op: Move, t: Type, text: str, span: Span) -> Reason:
    text = text if op.written is None else source_text(op.written)
    fix = copy_fix(copy_call(t, text), op.span, "keep a copy")
    return Reason(Code.MOVED_VALUE, "is used after it was moved", (Note(op.span or span, "moved here"),), fix)


class MaybeUninit:
    backward = False

    def __init__(self, body: Body, fields: Fields) -> None:
        self.body = body
        self.fields = fields

    def bottom(self) -> Uninit:
        return None

    def boundary(self) -> Uninit:
        return Unset(sum(1 << i for i, d in enumerate(self.body.locals) if d.kind in TRACKED_UNINIT), {})

    def join(self, a: Uninit, b: Uninit) -> Uninit:
        return join_reached(a, b, merged_unset)

    def moved(self, ops: tuple[Operand, ...], span: Span) -> dict[Local, Reason]:
        out: dict[Local, Reason] = {}
        for op in ops:
            if isinstance(op, Move) and moves_whole(self.body, op.place) and self.body.locals[op.place.local].name:
                decl = self.body.locals[op.place.local]
                out[op.place.local] = moved_reason(op, decl.ty, decl.name or "it", span)
        return out

    def moved_parts(self, ops: tuple[Operand, ...], span: Span) -> dict[Place, Reason]:
        out: dict[Place, Reason] = {}
        for op in ops:
            if isinstance(op, Move) and moves_part(self.body, op.place, self.fields):
                t, text = place_type(self.body, op.place, self.fields), place_text(self.body, op.place, self.fields)
                out[op.place] = moved_reason(op, t, text, span)
        return out

    def transfer(self, state: Uninit, node: Statement | Terminator) -> Uninit:
        return self.with_parts(self.effect(state, node, node.defined), node, node.written)

    def with_parts(self, state: Uninit, node: Statement | Terminator, target: Place | None) -> Uninit:
        if state is None or not isinstance(node, MOVING):
            return state
        parts = {**state.parts, **self.moved_parts(node_operands(node), node.span)}
        if target is not None:
            parts = {place: reason for place, reason in parts.items() if not nested(target, place)}
        return state if parts == state.parts else replace(state, parts=parts)

    def unwind(self, state: Uninit, node: Terminator, cleanup: BlockId) -> Uninit:
        return self.with_parts(self.effect(state, node, None), node, None)

    def effect(self, state: Uninit, node: Statement | Terminator, local: Local | None) -> Uninit:
        if state is not None and isinstance(node, Delete):
            how = "is used after `del` removed it" if node.explicit else DELETED_BY_EXCEPT
            reason = Reason(Code.UNBOUND_VARIABLE, how, (Note(node.span, "deleted here"),))
            return Unset(state.unassigned, {**state.moved, node.place.local: reason}, state.parts)
        if state is None or not isinstance(node, Assign | Call | Await):
            return state
        moved = self.moved(node_operands(node), node.span)
        cleared = sum(1 << m for m in moved) | (0 if local is None else 1 << local)
        if not moved and not (state.unassigned & cleared or local in state.moved):
            return state
        kept = {k: v for k, v in state.moved.items() if k != local} if local in state.moved else state.moved
        if local is not None:
            moved.pop(local, None)
        return Unset(state.unassigned & ~cleared, {**kept, **moved} if moved else kept, state.parts)
