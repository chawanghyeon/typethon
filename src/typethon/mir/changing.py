from collections.abc import Mapping
from dataclasses import replace

from typethon.middle.types import Kind
from typethon.mir.body import (
    Assign,
    Await,
    Body,
    Call,
    Copy,
    Deref,
    Local,
    Lookup,
    Operand,
    Place,
    Ref,
    RefKind,
    Statement,
    Terminator,
    Use,
    assigns,
    called_function,
)
from typethon.mir.lending import Roots, changes

LENT_READ_ONLY = (Kind.READ, Kind.CAPTURE)


class Changing:
    def __init__(self, body: Body, roots: Mapping[str, Roots]) -> None:
        self.body, self.roots = body, roots
        self.seen: set[Local] = set()
        self.writers: dict[Local, list[tuple[int, int | None]]] = {}
        for b, block in enumerate(body.blocks):
            for k, node in enumerate([*block.statements, block.terminator]):
                target = node.written
                if target is not None and not target.projection:
                    self.writers.setdefault(target.local, []).append((b, k if k < len(block.statements) else None))

    def run(self) -> bool:
        pending = self.given_to_change()
        before = [decl.ref for decl in self.body.locals]
        while pending:
            local = pending.pop()
            decl = self.body.locals[local]
            if local in self.seen or decl.ref is None or decl.kind in LENT_READ_ONLY:
                continue
            self.seen.add(local)
            self.body.locals[local] = replace(decl, ref=RefKind.MUT)
            pending += [source for b, k in self.writers.get(local, []) for source in self.lent_by(b, k)]
        return before != [decl.ref for decl in self.body.locals]

    def given_to_change(self) -> list[Local]:
        ends = [block.terminator for block in self.body.blocks]
        found = [end.written for end in ends if self.lender(end) is not None]
        lent = [place.local for place in found if place is not None]
        whole = [Place(at, (Deref(),)) for at in lent]
        given = [s for s in assigns(self.body) if isinstance(s.rvalue, Ref) and s.rvalue.place in whole]
        lent += [s.place.local for s in given]
        return [at for at in lent if self.body.locals[at].ref is RefKind.MUT or changes(self.body, at)]

    def lender(self, node: Terminator) -> Roots | None:
        if isinstance(node, Await):
            made = [end for block in self.body.blocks if (end := block.terminator).written == node.future]
            return next((self.lender(end) for end in made if isinstance(end, Call)), None)
        name = called_function(node)
        return None if name is None else self.roots.get(name)

    def lent_by(self, b: int, k: int | None) -> list[Local]:
        block = self.body.blocks[b]
        if k is None:
            return self.arguments(block.terminator)
        node = block.statements[k]
        block.statements[k] = changed = lent_to_change(node)
        return sources(changed)

    def arguments(self, node: Terminator) -> list[Local]:
        roots = self.lender(node)
        if isinstance(node, Await):
            made = [end for block in self.body.blocks if (end := block.terminator).written == node.future]
            return [local for end in made for local in self.arguments(end)]
        if roots is None or not isinstance(node, Call):
            return []
        return [referred(op) for i, op in enumerate(node.args) if i in roots.params and isinstance(op, Copy)]


def referred(op: Operand) -> Local:
    assert isinstance(op, Copy)
    return op.place.local


def lent_to_change(node: Statement) -> Statement:
    if not isinstance(node, Assign) or not isinstance(node.rvalue, Ref | Lookup):
        return node
    return replace(node, rvalue=replace(node.rvalue, kind=RefKind.MUT))


def sources(node: Statement) -> list[Local]:
    if not isinstance(node, Assign):
        return []
    if isinstance(node.rvalue, Ref | Lookup):
        return [node.rvalue.place.local]
    given = node.rvalue.operand if isinstance(node.rvalue, Use) else None
    return [given.place.local] if isinstance(given, Copy) else []
