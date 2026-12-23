from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field

from typethon.middle.program import INIT, ONCE, Extern, FnDef, Func, Intrinsic, Program, RefMode
from typethon.middle.special import SPECIAL, family
from typethon.middle.types import (
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    DynT,
    FnT,
    IterT,
    Kind,
    OptT,
    Type,
    components,
    holds_loans,
    immutable,
)
from typethon.middle.web_model import hook_names
from typethon.mir.body import (
    Aggregate,
    Assign,
    Await,
    Body,
    Call,
    Copy,
    Deref,
    Drop,
    Field,
    Keep,
    Lookup,
    Move,
    Operand,
    Place,
    Ref,
    RefKind,
    Rvalue,
    Statement,
    Terminator,
    Use,
    node_operands,
    place_type,
    project_type,
    rvalue_operands,
    written,
)

Node = Statement | Terminator
STARTING = (INIT, "$lifespan")


@dataclass
class Effect:
    reads: set[str] = field(default_factory=set)
    writes: set[str] = field(default_factory=set)

    def include(self, other: "Effect") -> bool:
        before = len(self.reads) + len(self.writes)
        self.reads |= other.reads
        self.writes |= other.writes
        return len(self.reads) + len(self.writes) > before


def boxed_funcs(bodies: list[Body]) -> set[str]:
    return {
        s.rvalue.func
        for body in bodies
        for block in body.blocks
        for s in block.statements
        if isinstance(s, Assign) and isinstance(s.rvalue, Aggregate) and s.rvalue.func is not None
    }


def spread(t: Type) -> list[Type]:
    return [t, *(part for inner in components(t) for part in spread(inner))]


@dataclass
class Roots:
    params: set[int] = field(default_factory=set)
    names: set[str] = field(default_factory=set)


def lending_params(prog: Program) -> dict[str, Roots]:
    made = {name: func for name, func in prog.funcs.items() if isinstance(func.ret, ClassT) and holds_loans(func.ret)}
    return {name: Roots({i for i, p in enumerate(func.params) if not immutable(p.type)}) for name, func in made.items()}


COPIED_FROM = {
    Intrinsic.LIST_VIEW: slice(0, 1),
    Intrinsic.LIST_VIEW_TAKE: slice(0, 1),
    Intrinsic.SORTED_BY: slice(1, 2),
}


def lends_or_views(func: Func) -> bool:
    return func.lends is not RefMode.NEVER or func.viewing


def nodes(body: Body) -> list[Node]:
    return [node for block in body.blocks for node in [*block.statements, block.terminator]]


def assigns(body: Body) -> list[Assign]:
    return [node for node in nodes(body) if isinstance(node, Assign)]


def reaching_result(body: Body, given: Callable[[Assign], set[int]]) -> set[int]:
    found, size = {0}, 0
    while size < len(found):
        size = len(found)
        for s in assigns(body):
            if s.place.local in found and not s.place.projection:
                found |= given(s)
    return found


def passes_on(rv: Rvalue) -> bool:
    return isinstance(rv, Use) or (isinstance(rv, Aggregate) and isinstance(rv.ty, OptT))


def results(body: Body) -> set[int]:
    def moved(s: Assign) -> set[int]:
        places = [op.place for op in rvalue_operands(s.rvalue) if isinstance(op, Move) and passes_on(s.rvalue)]
        return {place.local for place in places if not place.projection}

    return reaching_result(body, moved)


def lent_on(body: Body) -> set[int]:
    if body.locals[0].ref is None:
        return set()
    found = reaching_result(body, lambda s: {s.rvalue.place.local} if isinstance(s.rvalue, Ref) else set())
    return {local for local in found if local == 0 or body.locals[local].ref is not None}


def changes(body: Body, local: int) -> bool:
    lent, pending, seen = lent_on(body), [local], {0} - {local}
    while pending:
        held = pending.pop()
        seen.add(held)
        for s in assigns(body):
            if s.place.local == held and s.place.projection:
                return True
            if isinstance(s.rvalue, Ref) and s.rvalue.kind is RefKind.MUT and s.rvalue.place.local == held:
                if s.place.local not in lent:
                    return True
                pending += [s.place.local] if s.place.local not in seen else []
    return False


def places_in(operands: Iterable[Operand]) -> list[int]:
    return [op.place.local for op in operands if isinstance(op, Copy | Move)]


class Effects:
    def __init__(self, prog: Program, bodies: list[Body], awaited: Collection[tuple[str, str]] = ()) -> None:
        self.prog = prog
        self.awaited = awaited
        self.types = {d.text: d.ty for b in bodies for d in b.locals if d.kind is Kind.GLOBAL}
        self.fields = prog.fields()
        self.special = [name for name in prog.funcs if name.rpartition(".")[2] in SPECIAL]
        self.hooks = [name for m in prog.models.values() for name in hook_names(m)]
        self.values = {t.func for b in bodies for d in b.locals for t in spread(d.ty) if isinstance(t, ClosureT)}
        self.values |= boxed_funcs(bodies)
        self.of = {body.name: self.own(body) for body in bodies}
        self.lending = lending_params(prog)
        self.roots = {body.name: Roots() for body in bodies if lends_or_views(prog.funcs[body.name])}
        for _ in self.roots:
            for body in bodies:
                if body.name in self.roots:
                    self.roots[body.name] = self.lent_from(body)
        for body in bodies:
            self.of[body.name].writes |= self.changed_through(body)
        self.settle({body.name: self.called(body) for body in bodies})
        self.changed = {written for name, e in self.of.items() if name != INIT for written in e.writes}
        self.replaced = {
            found
            for body in bodies
            if body.name not in STARTING
            for s in assigns(body)
            for found in self.stored(body, s)
        }

    def stored(self, body: Body, s: Assign) -> list[tuple[str, str]]:
        steps, decl = s.place.projection, body.locals[s.place.local]
        if not steps or not isinstance(steps[-1], Field):
            whole = decl.kind is Kind.GLOBAL and set(steps) <= {Deref()}
            return [("", decl.text)] if whole else []
        owner = place_type(body, Place(s.place.local, steps[:-1]), self.fields)
        return [(owner.name, steps[-1].name)] if isinstance(owner, ClassT | DynT) else []

    def steady(self, body: Body, place: Place) -> bool:
        ty = body.locals[place.local].ty
        for step in place.projection:
            if isinstance(step, Deref):
                continue
            if not isinstance(step, Field) or not isinstance(ty, ClassT | DynT):
                return False
            if (ty.name, step.name) in self.replaced:
                return False
            ty = project_type(ty, step, self.fields)
        return True

    def lent_from(self, body: Body) -> Roots:
        found, pending, seen = Roots(), [0], set()
        while pending:
            local = pending.pop()
            if local in seen:
                continue
            seen.add(local)
            if 1 <= local <= body.arg_count:
                found.params.add(local - 1)
            elif body.locals[local].kind is Kind.GLOBAL:
                found.names.add(body.locals[local].text)
            for node in nodes(body):
                if written(node) == Place(local):
                    pending += self.sources(node, found)
                elif isinstance(node, Keep) and node.holder == local:
                    pending.append(node.place.local)
        if self.prog.funcs[body.name].viewing:
            found.params |= {i for i, p in enumerate(self.prog.funcs[body.name].params) if not immutable(p.type)}
            found.names |= self.of[body.name].reads
        return found

    def made_coroutine(self, node: Node) -> Func | None:
        func = self.prog.funcs[node.callee.name] if isinstance(node, Call) and isinstance(node.callee, FnDef) else None
        return func if func is not None and func.coroutine else None

    def rooted(self, node: Node) -> Roots | None:
        lender = node.callee if isinstance(node, Call) else None
        return self.roots.get(lender.name) if isinstance(lender, FnDef) else None

    def awaited_lender(self, body: Body, node: Node) -> str | None:
        if not isinstance(node, Await) or node.destination is None:
            return None
        t = body.locals[node.future.local].ty
        func = self.prog.funcs.get(t.func) if isinstance(t, CoroT) else None
        return func.name if func is not None and lends_or_views(func) else None

    def sources(self, node: Node, found: Roots) -> list[int]:
        if isinstance(node, Await):
            return [node.future.local]
        roots = self.rooted(node)
        if roots is not None:
            found.names |= roots.names
            return places_in(op for i, op in enumerate(node_operands(node)) if i in roots.params)
        if isinstance(node, Call) and node.callee in COPIED_FROM:
            return places_in(node.args[COPIED_FROM[node.callee]])
        if not isinstance(node, Assign):
            return []
        rv = node.rvalue
        if isinstance(rv, Ref | Lookup):
            return [rv.place.local]
        given = rv.operands if isinstance(rv, Aggregate) else (rv.operand,) if isinstance(rv, Use) else ()
        return places_in(given)

    def viewed_by(self, node: Node, lender: str | None) -> bool:
        name = lender or (node.callee.name if isinstance(node, Call) and isinstance(node.callee, FnDef) else None)
        func = None if name is None else self.prog.funcs.get(name)
        return func is not None and func.viewing

    def changed_through(self, body: Body) -> set[str]:
        names: set[str] = set()
        for node in nodes(body):
            lender, dest = self.awaited_lender(body, node), written(node)
            if self.viewed_by(node, lender):
                continue
            roots = self.rooted(node) if lender is None else self.roots.get(lender)
            if roots is not None and dest is not None and changes(body, dest.local):
                names |= roots.names
        return names

    def own(self, body: Body) -> Effect:
        effect = Effect()
        shared = {i: d.text for i, d in enumerate(body.locals) if d.kind is Kind.GLOBAL}
        lent = {local for local in lent_on(body) if not changes(body, local)}
        for block in body.blocks if shared else []:
            for node in [*block.statements, block.terminator]:
                self.touch(node, shared, effect, lent)
        effect.writes = {name for name in effect.writes if not name.startswith(ONCE)}
        return effect

    def touch(self, node: Node, shared: dict[int, str], effect: Effect, lent: set[int]) -> None:
        for op in node_operands(node):
            if isinstance(op, Copy | Move) and op.place.local in shared:
                effect.reads.add(shared[op.place.local])
        if not isinstance(node, Assign):
            return
        if node.place.local in shared:
            effect.writes.add(shared[node.place.local])
        source = getattr(node.rvalue, "place", None)
        if isinstance(source, Place) and source.local in shared:
            changed = isinstance(node.rvalue, Ref) and node.rvalue.kind is RefKind.MUT and node.place.local not in lent
            (effect.writes if changed else effect.reads).add(shared[source.local])

    def called(self, body: Body) -> set[str]:
        return {name for node in nodes(body) for name in self.callees(body, node)}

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
        stored = self.values if node.callee is Intrinsic.CALL and any(isinstance(t, BoxFnT) for t in types) else []
        return [*self.resumed(types), *stored, *self.implied(types), *(self.hooks if hooked else [])]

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
