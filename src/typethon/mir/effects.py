from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from typethon.middle.program import (
    INIT,
    ONCE,
    Extern,
    FnDef,
    Func,
    Intrinsic,
    NewException,
    Param,
    Program,
    SystemFn,
)
from typethon.middle.special import SHOWING, SHOWN_BY, SPECIAL, family, reached_classes, reached_types
from typethon.middle.types import (
    CATCH_ALL,
    TEXTS,
    AsyncIterT,
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    DynT,
    FnT,
    IterT,
    Kind,
    Mode,
    OptT,
    Type,
    UnionT,
    components,
    holds_loans,
    immutable,
    members_of,
    required_type,
)
from typethon.middle.web_model import hook_names
from typethon.mir.body import (
    Aggregate,
    Assign,
    Await,
    Body,
    Call,
    Catch,
    Copy,
    Deref,
    Downcast,
    Drop,
    Field,
    Keep,
    LocalDecl,
    Lookup,
    Make,
    Move,
    Operand,
    Place,
    Projection,
    Raise,
    Ref,
    RefKind,
    Rvalue,
    Statement,
    Terminator,
    Use,
    Yield,
    borrow_of,
    called_function,
    is_reference,
    node_operands,
    place_type,
    project_type,
    rvalue_operands,
    written,
)
from typethon.mir.dataflow import solve, states_before
from typethon.mir.drops import MaybeInit, field_path, tracked_paths
from typethon.mir.loans import lenders, reached_from
from typethon.syntax.astutil import suspended_tries

Node = Statement | Terminator
Slot = tuple[str, str]
STARTING = (INIT, "$lifespan")
PARAMETER, GROWN = "$parameter", "$grown"
Running = Call | Drop | Await | Yield
RUNNABLE = FnT | ClosureT | IterT | CoroT
QUIET = SystemFn | NewException | Raise | Make | Catch


@dataclass
class Effect:
    reads: set[str] = field(default_factory=set)
    writes: set[str] = field(default_factory=set)
    stores: set[Slot] = field(default_factory=set)
    empties: set[Slot] = field(default_factory=set)

    @property
    def size(self) -> int:
        return len(self.reads) + len(self.writes) + len(self.stores) + len(self.empties)

    def include(self, other: "Effect") -> bool:
        before = self.size
        self.reads |= other.reads
        self.writes |= other.writes
        self.stores |= other.stores
        self.empties |= other.empties
        return self.size > before


@dataclass(frozen=True)
class FunctionValue:
    func: str
    sig: FnT
    owned: bool

    def called_as(self, t: Type) -> bool:
        if isinstance(t, BoxFnT):
            return self.owned and self.sig.params == t.sig.params
        return isinstance(t, FnT) and self.sig.params == t.params


def function_values(bodies: list[Body]) -> set[FunctionValue]:
    made = [s.rvalue for body in bodies for s in assigns(body) if isinstance(s.rvalue, Aggregate)]
    owned = {FunctionValue(rv.func, rv.ty.sig, True) for rv in made if rv.func and isinstance(rv.ty, BoxFnT)}
    held = [t for body in bodies for decl in body.locals for t in spread(decl.ty) if isinstance(t, ClosureT)]
    return owned | {FunctionValue(t.func, t.sig, False) for t in held}


def spread(t: Type) -> list[Type]:
    return [t, *(part for inner in components(t) for part in spread(inner))]


@dataclass
class Roots:
    params: set[int] = field(default_factory=set)
    names: set[str] = field(default_factory=set)

    def joined(self, other: "Roots") -> "Roots":
        return Roots(self.params | other.params, self.names | other.names)


def lending_params(prog: Program) -> dict[str, Roots]:
    made = {name: func for name, func in prog.funcs.items() if isinstance(func.ret, ClassT) and holds_loans(func.ret)}
    return {name: Roots({i for i, p in enumerate(func.params) if not immutable(p.type)}) for name, func in made.items()}


def lent_by_signature(prog: Program, func: Func) -> Roots:
    if not func.borrows:
        return Roots()
    wanted = members_of(required_type(func.returned))
    names = {name for t in wanted if isinstance(t, ClassT | DynT) for name in family(prog.classes, t)}

    def holds(p: Param) -> bool:
        parts = list(reached_types(prog.classes, p.type))
        return any(t in wanted or (isinstance(t, ClassT) and t.name in names) for t in parts)

    changing = [(i, p) for i, p in enumerate(func.params) if p.mode is not Mode.OWN and not immutable(p.type)]
    return Roots({i for i, p in changing if holds(p)})


COPIED_FROM = {
    Intrinsic.LIST_VIEW: slice(0, 1),
    Intrinsic.LIST_VIEW_TAKE: slice(0, 1),
    Intrinsic.SORTED_BY: slice(1, 2),
}


def lends_or_views(func: Func) -> bool:
    return func.lends or func.viewing


def nodes(body: Body) -> list[Node]:
    return [node for block in body.blocks for node in [*block.statements, block.terminator]]


def lent_pair(node: Node) -> tuple[int, int] | None:
    if isinstance(node, Keep):
        return node.holder, node.place.local
    rv = borrow_of(node)
    return (node.place.local, rv.place.local) if rv is not None and isinstance(node, Assign) else None


def idle_drops(body: Body) -> set[int]:
    analysis = MaybeInit(body, tracked_paths(body))
    entry = solve(body, analysis)
    idle, needed = set(), set()
    for b, block in enumerate(body.blocks):
        states = states_before(body, analysis, entry, b)
        for stmt, state in zip(block.statements, states, strict=False):
            path = field_path(stmt.place) if isinstance(stmt, Drop) else None
            known = path is not None and path in analysis.bit
            held = state is not None and (path is None or not known or analysis.has(state[0], path))
            (needed if held else idle).add(id(stmt))
    return idle - needed


def made_present(body: Body, node: Node) -> bool:
    if not isinstance(node, Assign):
        return False
    rv = node.rvalue
    if isinstance(rv, Use) and isinstance(rv.operand, Move | Copy) and not rv.operand.place.projection:
        made = [other for other in nodes(body) if written(other) == rv.operand.place]
        return bool(made) and all(wraps_value(other) for other in made)
    return wraps_value(node)


def wraps_value(node: Node) -> bool:
    rv = node.rvalue if isinstance(node, Assign) else None
    return isinstance(rv, Aggregate) and isinstance(rv.ty, OptT) and bool(rv.operands)


def assigns(body: Body) -> list[Assign]:
    return [node for node in nodes(body) if isinstance(node, Assign)]


def closures_made(body: Body) -> dict[int, list[Aggregate]]:
    found: dict[int, list[Aggregate]] = {}
    for s in assigns(body):
        if isinstance(s.rvalue, Aggregate) and isinstance(s.rvalue.ty, ClosureT):
            found.setdefault(s.place.local, []).append(s.rvalue)
    return found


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


def unshared(decl: LocalDecl) -> bool:
    lent = decl.ref is not None or decl.kind is Kind.GLOBAL or decl.shallow
    return not lent and not holds_loans(decl.ty)


def changed_params(found: dict[str, Effect], how: str) -> dict[str, set[int]]:
    return {name: {int(at) for tag, at in effect.stores if tag == how} for name, effect in found.items()}


class Effects:
    def __init__(self, prog: Program, bodies: list[Body]) -> None:
        self.prog = prog
        self.awaited: set[tuple[str, str]] = set()
        self.types = {d.text: d.ty for b in bodies for d in b.locals if d.kind is Kind.GLOBAL}
        self.shareable = {part for t in self.types.values() for part in reached_types(prog.classes, t)}
        self.fields = prog.fields()
        self.special = [name for name in prog.funcs if name.rpartition(".")[2] in SPECIAL]
        self.hooks = [name for m in prog.models.values() for name in hook_names(m)]
        self.values = function_values(bodies)
        self.deleting = {name.removesuffix(".__del__") for name in self.special if name.endswith(".__del__")}
        self.finalized: dict[Type, list[str]] = {}
        self.idle = {drop for body in bodies if self.finalizes(body) for drop in idle_drops(body)}
        self.closing = self.closing_generators(bodies)
        self.lent = {body.name: lenders(body.locals, body.blocks) for body in bodies}
        self.made = {body.name: closures_made(body) for body in bodies}
        self.of = {body.name: self.own(body) for body in bodies}
        self.whole: dict[str, set[int]] = {}
        self.grown: dict[str, set[int]] = {}
        self.find_stores(bodies)
        self.lending = lending_params(prog)
        self.roots = {body.name: Roots() for body in bodies if lends_or_views(prog.funcs[body.name])}
        families = {name: self.overrides(FnDef(name, virtual=True)) for name in self.roots if prog.funcs[name].receiver}
        written = {name: lent_by_signature(prog, prog.funcs[name]) for name in self.roots}
        for _ in self.roots:
            for body in bodies:
                if body.name in self.roots:
                    self.roots[body.name] = self.lent_from(body).joined(written[body.name])
            for name, others in families.items():
                for other in others:
                    self.roots[name] = self.roots[name].joined(self.roots.get(other, Roots()))
        for body in bodies:
            self.of[body.name].writes |= self.changed_through(body)
        self.calls = {body.name: self.called(body) for body in bodies}
        self.settle(self.calls)
        self.changed = {written for name, e in self.of.items() if name != INIT for written in e.writes}
        self.anywhere = self.union(name for name in self.of if name not in STARTING)
        self.spawned = self.reached_calls(self.tasks(bodies))
        self.in_tasks = self.union(self.spawned)
        self.captured = self.captured_params(bodies)
        self.share(bodies)

    def union(self, names: Iterable[str]) -> Effect:
        effect = Effect()
        for name in names:
            effect.include(self.of.get(name, Effect()))
        return effect

    def tasks(self, bodies: list[Body]) -> set[str]:
        spawns = [
            (body, node)
            for body in bodies
            for node in nodes(body)
            if isinstance(node, Call) and node.callee is Intrinsic.SPAWN
        ]
        given = [body.locals[local].ty for body, node in spawns for local in places_in(node.args)]
        closed_later = {name for name, func in self.prog.funcs.items() if isinstance(func.ret, AsyncIterT)}
        return closed_later | {t.func for t in given if isinstance(t, CoroT)}

    def reached_calls(self, start: Iterable[str]) -> set[str]:
        found = set(start)
        pending = list(found)
        while pending:
            called = self.calls.get(pending.pop(), set()) - found
            found |= called
            pending += called
        return found

    def meanwhile(self, body: Body) -> Effect:
        return self.anywhere if self.prog.web is not None or body.name in self.spawned else self.in_tasks

    def changed_meanwhile(self, body: Body, place: Place) -> bool:
        decl, others = body.locals[place.local], self.meanwhile(body)
        if decl.kind is Kind.GLOBAL:
            return decl.text in others.writes and self.refilled(body, place, others.stores)
        return self.may_be_shared(decl) and self.refilled(body, place, others.stores)

    def may_be_shared(self, decl: LocalDecl) -> bool:
        if decl.ref is None:
            return False
        kinds = family(self.prog.classes, decl.ty) if isinstance(decl.ty, ClassT | DynT) else []
        return decl.ty in self.shareable or any(ClassT(name) in self.shareable for name in kinds)

    def closing_generators(self, bodies: list[Body]) -> set[str]:
        found = {name for name, func in self.prog.funcs.items() if func.generator and self.cleans_up(func)}
        generators = [body for body in bodies if self.prog.funcs[body.name].generator]
        size = -1
        while size < len(found):
            size = len(found)
            found |= {body.name for body in generators if self.closing_locals(body, found)}
        return found

    def cleans_up(self, func: Func) -> bool:
        caught = [self.prog.catches.get(handler, ()) for t in suspended_tries(func.node) for handler in t.handlers]
        return any(CATCH_ALL in errors for errors in caught)

    def closing_locals(self, body: Body, closing: set[str]) -> set[int]:
        owned = [(local, decl.ty) for local, decl in enumerate(body.locals) if decl.ref is None]
        return {local for local, t in owned if isinstance(t, IterT) and t.func in closing}

    def finalizes(self, body: Body) -> bool:
        return bool(self.deleting) and any(self.finalizers(decl.ty) for decl in body.locals if decl.owns_heap)

    def finalizers(self, t: Type) -> list[str]:
        if t in self.finalized or not self.deleting:
            return self.finalized.get(t, [])
        found, pending, seen = [], [t], set()
        while pending:
            for part in reached_types(self.prog.classes, pending.pop()):
                if part in seen:
                    continue
                seen.add(part)
                if isinstance(part, ClassT) and part.name in self.deleting:
                    found.append(f"{part.name}.__del__")
                if isinstance(part, BoxFnT):
                    pending += [p.type for func in self.called_through(part) for p in self.captures(func)]
        self.finalized[t] = found
        return found

    def captures(self, func: str) -> list[Param]:
        return [p for p in self.prog.funcs[func].params if p.captured]

    def called_through(self, t: Type) -> list[str]:
        return [value.func for value in self.values if value.called_as(t)]

    def filled(self, body: Body, place: Place, seen: frozenset[int] = frozenset()) -> set[Slot]:
        steps, decl = place.projection, body.locals[place.local]
        while steps:
            owner = place_type(body, Place(place.local, steps[:-1]), self.fields)
            if (slot := self.slot_of(owner, steps[-1])) is not None:
                return set() if unshared(decl) else {slot}
            if not isinstance(steps[-1], Deref | Downcast) and not isinstance(owner, OptT | UnionT):
                return set()
            steps = steps[:-1]
        if decl.kind is Kind.GLOBAL:
            return {("", decl.text)}
        if decl.ref is None or place.local in seen:
            return set()
        if 1 <= place.local <= body.arg_count:
            return {(PARAMETER, str(place.local - 1))}
        sources = self.lent_to(body, place)
        return {slot for source in sources for slot in self.filled(body, source, seen | {place.local})}

    def lent_to(self, body: Body, place: Place) -> list[Place]:
        return self.lent[body.name].get(place.local, [])

    def given_places(self, operands: Iterable[Operand]) -> list[tuple[int, Place]]:
        return [
            (i, op.place.project(Deref()))
            for i, op in enumerate(operands)
            if isinstance(op, Copy) and not op.place.projection
        ]

    def carried(self, body: Body, node: Node) -> list[Aggregate]:
        made = self.made[body.name]
        if not made or not isinstance(node, Running):
            return []
        given = [node.place.local] if isinstance(node, Drop) else places_in(node_operands(node))
        given += [node.future.local] if isinstance(node, Await) else []
        holders = [local for local in given if any(isinstance(t, RUNNABLE) for t in spread(body.locals[local].ty))]
        reached = {found for local in holders for found in reached_from(local, self.lent[body.name])}
        return [rv for local in sorted(reached) for rv in made.get(local, ())]

    def given_to(self, body: Body, node: Node, params: dict[str, set[int]]) -> list[Place]:
        called = [([rv.func], rv.operands) for rv in self.carried(body, node) if rv.func is not None]
        if isinstance(node, Call) and isinstance(node.callee, FnDef):
            called.append((self.overrides(node.callee), node.args))
        return [
            place
            for names, operands in called
            for i, place in self.given_places(operands)
            if any(i in params.get(name, ()) for name in names)
        ]

    def overwritten(self, body: Body, node: Node) -> list[Place]:
        if isinstance(node, Call) and node.callee is Intrinsic.SWAP:
            return [place for _, place in self.given_places(node.args)]
        return self.given_to(body, node, self.whole)

    def replaced(self, body: Body, node: Node) -> list[Place]:
        lent = [*self.overwritten(body, node), *self.given_to(body, node, self.grown)]
        assigned = [node.place] if isinstance(node, Assign) else []
        return [*assigned, *lent, *(source for place in lent for source in self.lent_to(body, place))]

    def lengthened(self, body: Body, node: Node) -> set[Slot]:
        places = self.given_to(body, node, self.grown)
        if isinstance(node, Call) and node.callee is Intrinsic.EXTEND:
            changed = self.given_places(node.args[:1])
            places = [place for _, place in changed if body.locals[place.local].ty in TEXTS]
        slots = {slot for place in places for slot in self.filled(body, place)}
        return {(GROWN, at) if tag == PARAMETER else (tag, at) for tag, at in slots}

    def stored(self, body: Body, node: Node) -> tuple[set[Slot], set[Slot]]:
        place = written(node)
        through = {slot for lent in self.overwritten(body, node) for slot in self.filled(body, lent)}
        if place is None or not (place.projection or body.locals[place.local].kind is Kind.GLOBAL):
            return through | self.lengthened(body, node), through
        slots = self.filled(body, place)
        optional = slots and isinstance(place_type(body, place, self.fields), OptT)
        return through | slots, through if optional and made_present(body, node) else through | slots

    def find_stores(self, bodies: list[Body]) -> None:
        growing, found = True, dict[str, Effect]()
        while growing:
            found.clear()
            for body in bodies:
                effect = found[body.name] = Effect()
                for node in nodes(body):
                    effect.include(Effect(set(), set(), *self.stored(body, node)))
            whole, grown = changed_params(found, PARAMETER), changed_params(found, GROWN)
            growing = (whole, grown) != (self.whole, self.grown)
            self.whole, self.grown = whole, grown
        for name, effect in found.items():
            self.of[name].stores = {slot for slot in effect.stores if slot[0] not in (PARAMETER, GROWN)}
            self.of[name].empties = {slot for slot in effect.empties if slot[0] not in (PARAMETER, GROWN)}

    def steady(self, body: Body, place: Place) -> bool:
        ty = body.locals[place.local].ty
        for step in place.projection:
            if not isinstance(step, Deref) and not (isinstance(step, Field) and isinstance(ty, ClassT | DynT)):
                return False
            ty = project_type(ty, step, self.fields)
        return not self.refilled(body, place, self.anywhere.stores)

    def slot_of(self, owner: Type, step: Projection) -> Slot | None:
        if not isinstance(step, Field) or not isinstance(owner, ClassT | DynT):
            return None
        return self.prog.chain(owner.name)[-1] if owner.name in self.prog.classes else owner.name, step.name

    def slots(self, body: Body, place: Place) -> list[Slot | None]:
        decl = body.locals[place.local]
        ty, found = decl.ty, list[Slot | None]([("", decl.text) if decl.kind is Kind.GLOBAL else None])
        for step in place.projection:
            if not isinstance(step, Deref | Downcast):
                found.append(self.slot_of(ty, step))
            ty = project_type(ty, step, self.fields)
        return found

    def refilled(self, body: Body, place: Place, stores: set[Slot]) -> bool:
        return any(slot in stores for slot in self.slots(body, place))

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

    def share(self, bodies: list[Body]) -> None:
        making = [(body, made) for body in bodies if (made := [n for n in nodes(body) if self.made_coroutine(n)])]
        held = -1
        while held < len(self.awaited):
            held = len(self.awaited)
            for body, made in making:
                shared = self.shared_in(body)
                self.awaited |= {slot for node in made for slot in self.shares(body, node, shared)}

    def shares(self, body: Body, node: Node, shared: dict[int, str]) -> set[tuple[str, str]]:
        func = self.made_coroutine(node)
        given = zip(node_operands(node), [] if func is None else func.params, strict=False)
        return {
            (func.name, p.name)
            for op, p in given
            if func is not None and isinstance(op, Copy) and op.place.local in shared and is_reference(body, op.place)
        }

    def shared_in(self, body: Body) -> dict[int, str]:
        params = self.prog.funcs[body.name].params
        shared = {i: d.text for i, d in enumerate(body.locals) if d.kind is Kind.GLOBAL and d.text in self.changed}
        shared |= {i: body.locals[i].text for i, p in enumerate(params, 1) if (body.name, p.name) in self.awaited}
        lent = [pair for node in nodes(body) if (pair := lent_pair(node)) is not None] if shared else []
        held = 0
        while held < len(shared):
            held = len(shared)
            for holder, source in lent:
                if source in shared and body.locals[holder].ref is not None:
                    shared.setdefault(holder, shared[source])
        return shared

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
        name = lender or called_function(node)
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
        growing = any(e.writes or e.stores for name, e in self.of.items() if name != INIT)
        while growing:
            pairs = [(name, callee) for name, called in calls.items() for callee in called if callee in self.of]
            growing = any([self.of[name].include(self.of[callee]) for name, callee in pairs])

    def callees(self, body: Body, node: Node) -> list[str]:
        if isinstance(node, Drop):
            t = place_type(body, node.place, self.fields)
            return [*self.resumed([t]), *(self.finalizers(t) if id(node) not in self.idle else [])]
        if isinstance(node, Await):
            return self.resumed([body.locals[node.future.local].ty])
        if not isinstance(node, Call) or isinstance(node.callee, QUIET):
            return []
        return self.overrides(node.callee) if isinstance(node.callee, FnDef) else self.reached(body, node)

    def reached(self, body: Body, node: Call) -> list[str]:
        types = [place_type(body, op.place, self.fields) for op in node.args if isinstance(op, Copy | Move)]
        shown = self.showing(types) if node.callee in SHOWING or not isinstance(node.callee, Intrinsic | Extern) else []
        if not isinstance(node.callee, Intrinsic | Extern):
            return shown
        hooked = isinstance(node.callee, Extern) or node.callee in (Intrinsic.MODEL_LOADS, Intrinsic.MODEL_DUMPS)
        boxed = [t for t in types if isinstance(t, BoxFnT)] if node.callee is Intrinsic.CALL else []
        stored = [func for t in boxed for func in self.called_through(t)]
        ended = self.implied([t for t in types if t not in boxed])
        return [*self.resumed(types), *stored, *shown, *ended, *(self.hooks if hooked else [])]

    def resumed(self, types: list[Type]) -> list[str]:
        found = [t.func for t in types if isinstance(t, IterT | CoroT | ClosureT)]
        return [*found, *(func for t in types if isinstance(t, FnT) for func in self.called_through(t))]

    def showing(self, types: list[Type]) -> list[str]:
        shown = [f"{cls}.{name}" for t in types for cls in reached_classes(self.prog.classes, t) for name in SHOWN_BY]
        return [name for name in shown if name in self.prog.funcs]

    def implied(self, types: list[Type]) -> list[str]:
        shown = any(isinstance(part, ClassT | DynT) for t in types for part in spread(t))
        return self.special if shown else [name for t in types for name in self.finalizers(t)]

    def overrides(self, callee: FnDef) -> list[str]:
        owner, _, method = callee.name.rpartition(".")
        if not callee.virtual:
            return [callee.name]
        return [f"{name}.{method}" for name in family(self.prog.classes, DynT(owner))]

    def at(self, body: Body, node: Node) -> Effect:
        return self.union(self.callees(body, node))

    def stores_at(self, body: Body, node: Node) -> Effect:
        effect = self.at(body, node)
        stores, empties = self.stored(body, node)
        effect.include(Effect(set(), set(), stores, empties))
        return effect

    def captured_params(self, bodies: list[Body]) -> dict[str, dict[int, set[str]]]:
        found: dict[str, dict[int, set[str]]] = {}
        for value in self.values:
            for i, p in enumerate(self.prog.funcs[value.func].params, 1):
                if value.owned and p.captured and p.mode is Mode.INOUT:
                    found.setdefault(value.func, {})[i] = {value.func}
        by_name = {body.name: body for body in bodies}
        pending = list(found)
        while pending:
            body = by_name.get(pending.pop())
            pending += [] if body is None else self.passed_on(body, found)
        return found

    def handed(self, body: Body) -> list[tuple[list[str], tuple[Operand, ...]]]:
        calls = [node for node in nodes(body) if isinstance(node, Call)]
        direct = [(self.overrides(node.callee), node.args) for node in calls if isinstance(node.callee, FnDef)]
        made = [rv for found in self.made[body.name].values() for rv in found]
        return [*direct, *(([rv.func], rv.operands) for rv in made if rv.func is not None)]

    def passed_on(self, body: Body, found: dict[str, dict[int, set[str]]]) -> list[str]:
        grown = []
        for names, operands in self.handed(body):
            for i, op in enumerate(operands, 1):
                given = self.holding(body, op.place, found[body.name]) if isinstance(op, Copy) else set()
                for name in names if given else []:
                    known = found.setdefault(name, {}).setdefault(i, set())
                    grown += [] if given <= known else [name]
                    known |= given
        return grown

    def holding(
        self, body: Body, place: Place, held: dict[int, set[str]], seen: frozenset[int] = frozenset()
    ) -> set[str]:
        if place.local in seen or not set(place.projection) <= {Deref()}:
            return set()
        sources = self.lent_to(body, place)
        found = [self.holding(body, source, held, seen | {place.local}) for source in sources]
        return held.get(place.local, set()).union(*found)
