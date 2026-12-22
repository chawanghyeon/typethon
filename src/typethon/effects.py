from dataclasses import dataclass, field

from typethon.mir import (
    Assign,
    Await,
    Body,
    Call,
    Copy,
    Drop,
    Move,
    Place,
    Ref,
    RefKind,
    Statement,
    Terminator,
    node_operands,
    place_type,
)
from typethon.program import INIT, Extern, FnDef, Intrinsic, Program
from typethon.special import SPECIAL, family
from typethon.types import ClassT, ClosureT, CoroT, DynT, FnT, IterT, Kind, Type, components
from typethon.web_model import Model

Node = Statement | Terminator


@dataclass
class Effect:
    reads: set[str] = field(default_factory=set)
    writes: set[str] = field(default_factory=set)

    def include(self, other: "Effect") -> bool:
        before = len(self.reads) + len(self.writes)
        self.reads |= other.reads
        self.writes |= other.writes
        return len(self.reads) + len(self.writes) > before


def spread(t: Type) -> list[Type]:
    return [t, *(part for inner in components(t) for part in spread(inner))]


def hook_names(m: Model) -> list[str]:
    checked = [
        name for table in (m.field_validators, m.before_validators) for names in table.values() for name in names
    ]
    return [*checked, *m.model_validators, *m.default_functions.values(), *(c.func for c in m.computed)]


class Effects:
    def __init__(self, prog: Program, bodies: list[Body]) -> None:
        self.prog = prog
        self.fields = prog.fields()
        self.special = [name for name in prog.funcs if name.rpartition(".")[2] in SPECIAL]
        self.hooks = [name for m in prog.models.values() for name in hook_names(m)]
        self.values = {t.func for b in bodies for d in b.locals for t in spread(d.ty) if isinstance(t, ClosureT)}
        self.of = {body.name: self.own(body) for body in bodies}
        self.settle({body.name: self.called(body) for body in bodies})
        self.changed = {written for name, e in self.of.items() if name != INIT for written in e.writes}

    def own(self, body: Body) -> Effect:
        effect = Effect()
        shared = {i: d.text for i, d in enumerate(body.locals) if d.kind is Kind.GLOBAL}
        for block in body.blocks if shared else []:
            for node in [*block.statements, block.terminator]:
                self.touch(node, shared, effect)
        return effect

    def touch(self, node: Node, shared: dict[int, str], effect: Effect) -> None:
        for op in node_operands(node):
            if isinstance(op, Copy | Move) and op.place.local in shared:
                effect.reads.add(shared[op.place.local])
        if not isinstance(node, Assign):
            return
        if node.place.local in shared:
            effect.writes.add(shared[node.place.local])
        source = getattr(node.rvalue, "place", None)
        if isinstance(source, Place) and source.local in shared:
            changes = isinstance(node.rvalue, Ref) and node.rvalue.kind is RefKind.MUT
            (effect.writes if changes else effect.reads).add(shared[source.local])

    def called(self, body: Body) -> set[str]:
        nodes = [node for block in body.blocks for node in [*block.statements, block.terminator]]
        return {name for node in nodes for name in self.callees(body, node)}

    def settle(self, calls: dict[str, set[str]]) -> None:
        growing = any(e.writes for name, e in self.of.items() if name != INIT)
        while growing:
            pairs = [(name, callee) for name, called in calls.items() for callee in called if callee in self.of]
            growing = any([self.of[name].include(self.of[callee]) for name, callee in pairs])

    def callees(self, body: Body, node: Node) -> list[str]:
        if isinstance(node, Drop):
            return self.resumed([body.locals[node.place.local].ty])
        if isinstance(node, Await):
            return self.resumed([body.locals[node.future.local].ty])
        if not isinstance(node, Call):
            return []
        if isinstance(node.callee, FnDef):
            return self.overrides(node.callee)
        if not isinstance(node.callee, Intrinsic | Extern):
            return []
        types = [place_type(body, op.place, self.fields) for op in node.args if isinstance(op, Copy | Move)]
        hooked = isinstance(node.callee, Extern) or node.callee in (Intrinsic.MODEL_LOADS, Intrinsic.MODEL_DUMPS)
        return [*self.resumed(types), *self.implied(types), *(self.hooks if hooked else [])]

    def resumed(self, types: list[Type]) -> list[str]:
        found = [t.func for t in types if isinstance(t, IterT | CoroT | ClosureT)]
        return [*found, *(self.values if any(isinstance(t, FnT) for t in types) else [])]

    def implied(self, types: list[Type]) -> list[str]:
        shown = any(isinstance(part, ClassT | DynT) for t in types for part in spread(t))
        return self.special if shown else []

    def overrides(self, callee: FnDef) -> list[str]:
        owner, _, method = callee.name.rpartition(".")
        if not callee.virtual:
            return [callee.name]
        return [f"{name}.{method}" for name in family(self.prog.classes, DynT(owner))]

    def at(self, body: Body, node: Node) -> Effect:
        effect = Effect()
        if self.changed:
            for name in self.callees(body, node):
                effect.include(self.of.get(name, Effect()))
        return effect
