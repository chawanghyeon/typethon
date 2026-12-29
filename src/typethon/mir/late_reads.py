from collections import Counter
from dataclasses import dataclass, replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Note, Span, error_in, help_only
from typethon.middle.function_names import LAMBDA, shown_name
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import FnDef, Func, Program
from typethon.middle.types import CoroT, Mode, TaskT, immutable
from typethon.mir.body import (
    Assign,
    Await,
    BlockId,
    Body,
    Call,
    Constant,
    Copy,
    Deref,
    Local,
    Move,
    Operand,
    Ref,
    RefKind,
    Statement,
    Terminator,
    Use,
    assigns,
    nodes,
    span_of_node,
)
from typethon.mir.dataflow import solve, states_before


@dataclass(frozen=True)
class Kept:
    holder: Local
    source: Local
    at: Span
    name: str
    ends: bool


Late = frozenset[Kept]


ITER = "iter"
GIVEN = ", or give `{}` the value as a parameter"
HANDED = (Intrinsic.SPAWN, Intrinsic.PREPARE, Intrinsic.JOIN_OF, Intrinsic.GATHER_OF)


def started_as(name: str) -> str:
    shown = shown_name(name)
    return ITER if shown == LAMBDA else shown


def hands_on(node: Statement | Terminator) -> bool:
    if isinstance(node, Call):
        return node.callee in HANDED
    rv = node.rvalue if isinstance(node, Assign) else None
    held = rv.operand if isinstance(rv, Use) else rv
    return isinstance(held, Copy | Move | Ref) and set(held.place.projection) <= {Deref()}


class LateReads:
    backward = False

    def __init__(self, body: Body, prog: Program, live: dict[int, frozenset[Local]]) -> None:
        self.body, self.prog, self.live = body, prog, live
        self.given = Counter(node.defined for node in nodes(body))
        self.copied = {
            node.place.local: node.rvalue.operand
            for node in assigns(body)
            if isinstance(node.rvalue, Use)
            and self.given[node.defined] == 1
            and body.locals[node.place.local].name is None
        }
        self.kept = {id(node): found for node in nodes(body) if isinstance(node, Call) and (found := self.keeps(node))}

    def source(self, op: Operand) -> Local | None:
        place = op.place if isinstance(op, Copy | Move) else None
        if place is None:
            return None
        unnamed = self.body.locals[place.local].name is None
        if unnamed and place.local in self.copied:
            return self.source(self.copied[place.local])
        return None if unnamed and place.projection else place.local

    def suspended(self, node: Call) -> Func | None:
        func = self.prog.funcs.get(node.callee.name) if isinstance(node.callee, FnDef) else None
        return func if func is not None and (func.generator or func.coroutine) else None

    def raises(self, node: Terminator) -> bool:
        if not isinstance(node, Call):
            return True
        timed = node.callee is Intrinsic.SLEEP_OF and isinstance(node.args[0], Constant)
        return not timed and node.callee not in HANDED and self.suspended(node) is None

    def keeps(self, node: Call) -> Late:
        func = self.suspended(node)
        if func is None or node.defined is None:
            return frozenset()
        given = [
            self.source(op)
            for p, op in zip(func.params, node.args, strict=False)
            if p.captured and p.mode is not Mode.INOUT and immutable(p.type)
        ]
        sources = [local for local in given if local is not None]
        return frozenset(Kept(node.defined, local, node.span, func.name, func.coroutine) for local in sources)

    def bottom(self) -> Late:
        return frozenset()

    def boundary(self) -> Late:
        return frozenset()

    def join(self, a: Late, b: Late) -> Late:
        return a | b

    def awaited(self, state: Late, node: Statement | Terminator, raised: bool = False) -> Late:
        if not isinstance(node, Await):
            return state
        waited = {k for k in state if k.holder in node.uses}
        ended = {k.at for k in waited} - {k.at for k in state if not k.ends}
        future = self.body.locals[node.future.local].ty
        several = isinstance(future, CoroT) and bool(future.parts)
        unsure = raised if several else len(ended) > 1
        return frozenset(k for k in state - waited if unsure or k.at not in ended)

    def transfer(self, state: Late, node: Statement | Terminator) -> Late:
        made = node.defined
        if not state and id(node) not in self.kept:
            return state
        found = {k for k in self.awaited(state, node) if k.holder != made}
        if made is not None and not isinstance(node, Await):
            whole = made > self.body.arg_count and self.given[made] == 1 and hands_on(node)
            found |= {replace(k, holder=made, ends=k.ends and whole) for k in state if k.holder in node.uses}
        known = {k.at for k in state}
        found |= {replace(k, ends=k.ends and k.at not in known) for k in self.kept.get(id(node), frozenset())}
        return frozenset(k for k in found if self.runs_after(k.holder, node))

    def runs_after(self, holder: Local, node: Statement | Terminator) -> bool:
        return holder in self.live[id(node)] or isinstance(self.body.locals[holder].ty, TaskT)

    def unwind(self, state: Late, node: Terminator, cleanup: BlockId) -> Late:
        if not self.raises(node):
            return frozenset()
        return frozenset(k for k in self.awaited(state, node, True) if self.runs_after(k.holder, node))

    def changed(self, node: Statement | Terminator) -> Local | None:
        if isinstance(node, Assign) and isinstance(node.rvalue, Ref) and node.rvalue.kind is RefKind.MUT:
            return node.rvalue.place.local
        return None if node.written is None else node.written.local

    def check(self) -> None:
        if not self.kept:
            return
        entry = solve(self.body, self)
        for b, block in enumerate(self.body.blocks):
            steps = [*block.statements, block.terminator]
            for node, state in zip(steps, states_before(self.body, self, entry, b), strict=True):
                changed = self.changed(node)
                late = [k for k in state if k.source == changed and self.runs_after(k.holder, node)]
                if late:
                    self.refuse(node, min(late, key=lambda k: (k.at.line, k.at.col)))

    def refuse(self, node: Statement | Terminator, kept: Kept) -> None:
        shown, name = self.body.locals[kept.source].name, started_as(kept.name)
        raise error_in(
            span_of_node(node),
            Code.SHARED_REFERENCE,
            f"`{shown}` is given another value while what `{name}` made is still used, and CPython would read the "
            f"new value there, where typethon keeps the one `{shown}` had",
            (Note(kept.at, f"it keeps the value of `{shown}` from here"),),
            help_only(f"assign the new value to another name{'' if name == ITER else GIVEN.format(name)}"),
        )
