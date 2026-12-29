from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from functools import partial

from typethon.diagnostics.errors import Span
from typethon.middle.callables import called_future
from typethon.middle.function_names import shown_name, starts
from typethon.middle.program import (
    ONCE,
    DerivedFn,
    Extern,
    FnDef,
    Func,
    Inline,
    Intrinsic,
    NewException,
    Param,
    Program,
)
from typethon.middle.special import (
    MOVING,
    SHOWING,
    SHOWN_BY,
    SPECIAL,
    ended_types,
    family,
    reached_classes,
    reached_types,
)
from typethon.middle.types import (
    CATCH_ALL,
    NONE,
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
    TaskT,
    Type,
    UnionT,
    components,
    holds_loans,
)
from typethon.mir.body import (
    Aggregate,
    Assign,
    Await,
    Body,
    Call,
    Catch,
    Constant,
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
    Node,
    Operand,
    Place,
    Projection,
    Raise,
    Ref,
    RefKind,
    Use,
    Yield,
    assigns,
    is_reference,
    node_operands,
    nodes,
    place_type,
    project_type,
    span_of_node,
)
from typethon.mir.dataflow import solve, states_before
from typethon.mir.drops import MaybeInit, field_path, tracked_paths
from typethon.mir.lending import (
    COPIED_FROM,
    LentChange,
    Roots,
    changes,
    changes_given,
    given_on,
    lending_params,
    lent_by_signature,
    lent_on,
    lent_pair,
    places_in,
)
from typethon.mir.loans import lenders, reached_from
from typethon.syntax.flow import suspended_tries

Slot = tuple[str, str]
Captured = dict[int, set[tuple[str, int]]]
PARAMETER, GROWN = "$parameter", "$grown"
Running = Call | Drop | Await | Yield
Handover = tuple[list[str], list[tuple[int, Place]]]
Made = tuple[str, list[Param], tuple[Operand, ...]]
RUNNABLE = FnT | ClosureT | IterT | CoroT
QUIET = Inline | NewException | Raise | Make | Catch
KEPT = Constant(None, NONE)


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
            return self.owned and self.sig.taken == t.sig.taken
        return isinstance(t, FnT) and self.sig.taken == t.taken


def function_values(bodies: list[Body]) -> set[FunctionValue]:
    made = [s.rvalue for body in bodies for s in assigns(body) if isinstance(s.rvalue, Aggregate)]
    owned = {FunctionValue(rv.func, rv.ty.sig, True) for rv in made if rv.func and isinstance(rv.ty, BoxFnT)}
    held = [t for body in bodies for decl in body.locals for t in spread(decl.ty) if isinstance(t, ClosureT)]
    return owned | {FunctionValue(t.func, t.sig, False) for t in held}


def spread(t: Type) -> list[Type]:
    return [t, *(part for inner in components(t) for part in spread(inner))]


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
        made = [other for other in nodes(body) if other.written == rv.operand.place]
        return bool(made) and all(wraps_value(other) for other in made)
    return wraps_value(node)


def wraps_value(node: Node) -> bool:
    rv = node.rvalue if isinstance(node, Assign) else None
    return isinstance(rv, Aggregate) and isinstance(rv.ty, OptT) and bool(rv.operands)


def closures_made(body: Body) -> dict[int, list[Aggregate]]:
    found: dict[int, list[Aggregate]] = {}
    for s in assigns(body):
        if isinstance(s.rvalue, Aggregate) and isinstance(s.rvalue.ty, ClosureT):
            found.setdefault(s.place.local, []).append(s.rvalue)
    return found


def unshared(decl: LocalDecl) -> bool:
    lent = decl.ref is not None or decl.kind is Kind.GLOBAL or decl.shallow
    return not lent and not holds_loans(decl.ty)


def changed_params(found: dict[str, Effect], how: str) -> dict[str, set[int]]:
    return {name: {int(at) for tag, at in effect.stores if tag == how} for name, effect in found.items()}


def field_owners(prog: Program) -> dict[Slot, str]:
    owners: dict[Slot, str] = {}
    pairs = [(name, proto) for name, held in prog.classes.items() for proto in sorted(held.protocols)]
    for name, proto in pairs:
        for step in prog.classes[proto].fields:
            slots = [(prog.chain(name)[-1], step), (proto, step)]
            joined = {owners.get(slot, slot[0]) for slot in slots}
            slots += [slot for slot, owner in owners.items() if slot[1] == step and owner in joined]
            owners.update(dict.fromkeys(slots, min(joined)))
    return owners


class Summaries:
    def __init__(self, prog: Program, bodies: list[Body]) -> None:
        self.prog = prog
        self.bodies = {body.name: body for body in bodies}
        self.awaited: set[tuple[str, str]] = set()
        self.types = {d.text: d.ty for b in bodies for d in b.locals if d.kind is Kind.GLOBAL}
        self.shareable = {part for t in self.types.values() for part in reached_types(prog.classes, t)}
        self.fields = prog.fields()
        self.owners = field_owners(prog)
        self.special = [name for name in prog.funcs if name.rpartition(".")[2] in SPECIAL]
        self.hooks = prog.hooks
        self.values = function_values(bodies)
        self.deleting = {name.removesuffix(".__del__") for name in self.special if name.endswith(".__del__")}
        self.finalized: dict[Type, list[str]] = {}
        self.left: list[str] = []
        self.left = self.left_by_tasks(bodies)
        self.idle: dict[str, set[int]] = {}
        self.lent: dict[str, dict[int, list[Place]]] = {}
        self.made: dict[str, dict[int, list[Aggregate]]] = {}
        self.handed_over: dict[int, tuple[Node, list[Handover]]] = {}
        for body in bodies:
            self.renew(body)
        self.closing = self.closing_generators(bodies)
        self.of = {body.name: self.own(body) for body in bodies}
        self.whole: dict[str, set[int]] = {}
        self.grown: dict[str, set[int]] = {}
        self.find_stores(bodies)
        self.lending = lending_params(prog)
        lenders_named = {name: func for name, func in prog.funcs.items() if func.lends}
        self.roots = {name: lent_by_signature(prog, func, self.types) for name, func in lenders_named.items()}
        self.find_lent({name: body for name, body in self.bodies.items() if name in self.roots})
        for body in bodies:
            self.of[body.name].writes |= {name for change in self.lent_changes(body) for name in change.lent}
        self.calls = {body.name: self.called(body) for body in bodies}
        self.settle(self.calls)
        self.changed = {written for name, e in self.of.items() if not starts(name) for written in e.writes}
        self.anywhere = self.union(name for name in self.of if name not in prog.runs_first)
        self.started = self.tasks(bodies)
        self.spawned = self.reached_calls(self.started)
        self.in_tasks = self.union(self.spawned)
        self.captured = self.captured_params()
        self.share(bodies)

    def renew(self, body: Body) -> None:
        self.idle[body.name] = idle_drops(body) if self.finalizes(body) else set()
        self.lent[body.name] = lenders(body.locals, body.blocks)
        self.made[body.name] = closures_made(body)
        self.handed_over.clear()

    def facts(self) -> tuple[object, ...]:
        stored = (self.whole, self.grown, self.of, self.roots)
        running = (self.calls, self.values, self.closing, self.started, self.awaited, self.captured)
        return (self.types, *stored, *running)

    def find_lent(self, bodies: dict[str, Body]) -> None:
        methods = [name for name in bodies if self.prog.funcs[name].receiver]
        families = {name: self.overrides(FnDef(name, virtual=True)) for name in methods}
        size = -1
        while size < sum(len(roots.lent) for roots in self.roots.values()):
            size = sum(len(roots.lent) for roots in self.roots.values())
            for name, body in bodies.items():
                self.roots[name] = self.roots[name].joined(Roots(lent=self.lent_from(body).lent))
            for name, others in families.items():
                for other in others:
                    self.roots[name] = self.roots[name].joined(self.roots.get(other, Roots()))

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
            if isinstance(node, Call) and node.callee in (Intrinsic.SPAWN, Intrinsic.PREPARE)
        ]
        given = [body.locals[local].ty for body, node in spawns for local in places_in(node.args)]
        closed_later = {name for name, func in self.prog.funcs.items() if isinstance(func.ret, AsyncIterT)}
        return closed_later.union(self.resumed([t for t in given if isinstance(t, CoroT)]), self.left)

    def reached_calls(self, start: Iterable[str]) -> set[str]:
        found = set(start)
        pending = list(found)
        while pending:
            called = self.calls.get(pending.pop(), set()) - found
            found |= called
            pending += called
        return found

    def beside(self, body: Body) -> bool:
        return self.prog.serves or self.prog.hosted or body.name in self.spawned

    def meanwhile(self, body: Body) -> Effect:
        return self.anywhere if self.beside(body) else self.in_tasks

    def running_meanwhile(self, body: Body, node: Node) -> list[str]:
        apart = isinstance(node, Await) and not self.beside(body)
        return sorted(self.started if apart else self.of.keys() - self.prog.runs_first)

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
        return any({CATCH_ALL, "BaseException", "GeneratorExit"}.intersection(errors) for errors in caught)

    def closing_locals(self, body: Body, closing: set[str]) -> set[int]:
        owned = [(local, decl.ty) for local, decl in enumerate(body.locals) if decl.ref is None]
        return {local for local, t in owned if isinstance(t, IterT) and t.func in closing}

    def finalizes(self, body: Body) -> bool:
        return bool(self.deleting) and any(self.finalizers(decl.ty) for decl in body.locals if decl.owns_heap)

    def left_by_tasks(self, bodies: list[Body]) -> list[str]:
        held = {t for body in bodies for decl in body.locals for t in spread(decl.ty)} if self.deleting else set()
        left = sorted({name for t in held if isinstance(t, TaskT) for name in self.finalizers(t)})
        self.finalized.clear()
        return left

    def keeps_tasks(self, t: Type) -> bool:
        if isinstance(t, ClassT):
            rules = self.prog.class_rules.get(t.name)
            return rules is not None and rules.keeps_tasks
        return isinstance(t, AsyncIterT) or (isinstance(t, CoroT) and t.builtin)

    def finalizers(self, t: Type) -> list[str]:
        if t in self.finalized or not self.deleting:
            return self.finalized.get(t, [])
        found, pending, seen = [], [t], set()
        while pending:
            for part in ended_types(self.prog.classes, pending.pop()):
                if part in seen:
                    continue
                seen.add(part)
                if isinstance(part, ClassT) and part.name in self.deleting:
                    found.append(f"{part.name}.__del__")
                if isinstance(part, BoxFnT):
                    pending += [p.type for func in self.called_through(part) for p in self.captures(func)]
        self.finalized[t] = [*found, *(self.left if any(map(self.keeps_tasks, seen)) else [])]
        return self.finalized[t]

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

    def runs(self, body: Body, node: Node) -> list[tuple[list[str], tuple[Operand, ...]]]:
        if not isinstance(node, Call):
            return []
        if isinstance(node.callee, FnDef):
            return [(self.overrides(node.callee), node.args)]
        called = node.args[0] if node.callee is Intrinsic.CALL else KEPT
        if not isinstance(called, Copy | Move):
            return []
        names = self.called_through(place_type(body, called.place, self.fields))
        return [([name], (*(KEPT for _ in self.captures(name)), *node.args[1:])) for name in names]

    def handovers(self, body: Body, node: Node) -> list[Handover]:
        if id(node) not in self.handed_over:
            carried = [([rv.func], rv.operands) for rv in self.carried(body, node) if rv.func is not None]
            given = [(names, self.given_places(operands)) for names, operands in [*carried, *self.runs(body, node)]]
            self.handed_over[id(node)] = node, [(names, places) for names, places in given if places]
        return self.handed_over[id(node)][1]

    def given_to(self, body: Body, node: Node, params: dict[str, set[int]]) -> list[Place]:
        return [
            place
            for names, places in self.handovers(body, node)
            for i, place in places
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
        place = node.written
        through = {slot for lent in self.overwritten(body, node) for slot in self.filled(body, lent)}
        if place is None or not (place.projection or body.locals[place.local].kind is Kind.GLOBAL):
            return through | self.lengthened(body, node), through
        slots = self.filled(body, place)
        optional = slots and isinstance(place_type(body, place, self.fields), OptT)
        return through | slots, through if optional and made_present(body, node) else through | slots

    def find_stores(self, bodies: list[Body]) -> None:
        growing, found = True, {body.name: Effect() for body in bodies}
        changing = [(body, node) for body in bodies for node in nodes(body)]
        while growing:
            for body, node in changing:
                found[body.name].include(Effect(set(), set(), *self.stored(body, node)))
            changing = [(body, node) for body, node in changing if self.handovers(body, node)]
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
        root = self.prog.chain(owner.name)[-1] if owner.name in self.prog.classes else owner.name
        return self.owners.get((root, step.name), root), step.name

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
            for node in nodes(body):
                if node.written == Place(local):
                    given, roots = self.sources(node), self.rooted(node)
                    found.lent.update({} if roots is None else roots.lent)
                    stored = [body.locals[at].text for at in given if body.locals[at].kind is Kind.GLOBAL]
                    found.lent.update((name, span_of_node(node)) for name in stored)
                    pending += given
                elif isinstance(node, Keep) and node.holder == local:
                    pending.append(node.place.local)
        return found

    def coroutine_calls(self, body: Body, node: Node) -> list[Made]:
        rv = node.rvalue if isinstance(node, Assign) else None
        func = rv.func if isinstance(rv, Aggregate) else None
        made = self.runs(body, node) if func is None or not isinstance(rv, Aggregate) else [([func], rv.operands)]
        calls = [(name, self.prog.funcs[name].params, given) for names, given in made for name in names]
        return [call for call in calls if self.prog.funcs[call[0]].coroutine]

    def share(self, bodies: list[Body]) -> None:
        making = [(body, [made for n in nodes(body) for made in self.coroutine_calls(body, n)]) for body in bodies]
        held = -1
        while held < len(self.awaited):
            held = len(self.awaited)
            for body, made in making:
                shared = self.shared_in(body) if made else {}
                self.awaited |= {slot for call in made for slot in self.shares(body, call, shared)}

    def shares(self, body: Body, made: Made, shared: dict[int, str]) -> set[tuple[str, str]]:
        name, params, given = made
        pairs = zip(given, params, strict=False)
        lent = [(op.place, p) for op, p in pairs if isinstance(op, Copy) and p.mode is not Mode.OWN]
        return {(name, p.name) for place, p in lent if place.local in shared and is_reference(body, place)}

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
        return func.name if func is not None and func.lends else None

    def sources(self, node: Node) -> list[int]:
        if isinstance(node, Await):
            return [node.future.local]
        roots = self.rooted(node)
        if roots is not None:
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

    def lent_changes(self, body: Body) -> list[LentChange]:
        return [LentChange(span_of_node(n), lent) for n in nodes(body) if (lent := self.lent_changed(body, n))]

    def lent_changed(self, body: Body, node: Node) -> dict[str, Span]:
        lender, dest = self.awaited_lender(body, node), node.written
        roots = self.rooted(node) if lender is None else self.roots.get(lender)
        return roots.lent if roots is not None and dest is not None and changes(body, dest.local) else {}

    def direct(self, body: Body) -> Iterator[tuple[Node, Effect]]:
        touch = self.touching(body)
        for node in nodes(body):
            effect = Effect(set(), set(self.lent_changed(body, node)), *self.stored(body, node))
            touch(node, effect)
            yield node, effect

    def own(self, body: Body) -> Effect:
        effect, touch = Effect(), self.touching(body)
        for node in nodes(body) if any(decl.kind is Kind.GLOBAL for decl in body.locals) else []:
            touch(node, effect)
        effect.writes = {name for name in effect.writes if not name.startswith(ONCE)}
        return effect

    def touching(self, body: Body) -> Callable[[Node, Effect], None]:
        shared = {i: d.text for i, d in enumerate(body.locals) if d.kind is Kind.GLOBAL}
        lent = {local for local in lent_on(body) if not changes(body, local)} if shared else set()
        return partial(self.touch, shared, lent)

    def touch(self, shared: dict[int, str], lent: set[int], node: Node, effect: Effect) -> None:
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

    def changed_from(self, body: Body) -> Iterator[tuple[str, int | None]]:
        touch = self.touching(body)
        for node in nodes(body):
            effect = self.union(self.callees(body, node))
            effect.writes |= set(self.lent_changed(body, node))
            touch(node, effect)
            yield from ((name, span_of_node(node).file) for name in effect.writes)

    def called(self, body: Body) -> set[str]:
        return {name for node in nodes(body) for name in self.callees(body, node)}

    def settle(self, calls: dict[str, set[str]]) -> None:
        growing = any(e.writes or e.stores for name, e in self.of.items() if not starts(name))
        while growing:
            pairs = [(name, callee) for name, called in calls.items() for callee in called if callee in self.of]
            growing = any([self.of[name].include(self.of[callee]) for name, callee in pairs])

    def callees(self, body: Body, node: Node) -> list[str]:
        if isinstance(node, Drop):
            t = place_type(body, node.place, self.fields)
            return [*self.resumed([t]), *(self.finalizers(t) if id(node) not in self.idle[body.name] else [])]
        if isinstance(node, Await):
            return self.resumed([body.locals[node.future.local].ty])
        if not isinstance(node, Call) or isinstance(node.callee, QUIET):
            return []
        return self.overrides(node.callee) if isinstance(node.callee, FnDef) else self.reached(body, node)

    def reached(self, body: Body, node: Call) -> list[str]:
        types = [place_type(body, op.place, self.fields) for op in node.args if isinstance(op, Copy | Move)]
        shown = (
            self.showing(types)
            if node.callee in SHOWING or not isinstance(node.callee, Intrinsic | Extern | DerivedFn)
            else []
        )
        if not isinstance(node.callee, Intrinsic | Extern | DerivedFn):
            return shown
        derived = node.callee if isinstance(node.callee, DerivedFn) else None
        started = [] if derived is None else [name for name in derived.reaches if name in self.prog.funcs]
        hooks = self.hooks if derived is not None and derived.runs else []
        boxed = [t for t in types if isinstance(t, BoxFnT)] if node.callee is Intrinsic.CALL else []
        stored = [func for t in boxed for func in self.called_through(t)]
        ended = self.implied([t for t in types if t not in boxed], node.callee in MOVING)
        swept = self.left if self.makes_handle(body, node) else []
        return [*self.resumed(types), *stored, *shown, *ended, *swept, *started, *hooks]

    def makes_handle(self, body: Body, node: Call) -> bool:
        made = None if node.written is None else place_type(body, node.written, self.fields)
        return node.callee in (Intrinsic.SPAWN, Intrinsic.PREPARE) or called_future(made) is not None

    def resumed(self, types: list[Type]) -> list[str]:
        waiting = [t for t in types if called_future(t) is not None]
        found = [t.func for t in types if isinstance(t, IterT | CoroT | ClosureT) and t not in waiting]
        found += [value.func for value in self.values if value.sig.ret in waiting]
        return [*found, *(func for t in types if isinstance(t, FnT) for func in self.called_through(t))]

    def showing(self, types: list[Type]) -> list[str]:
        shown = [f"{cls}.{name}" for t in types for cls in reached_classes(self.prog.classes, t) for name in SHOWN_BY]
        return [name for name in shown if name in self.prog.funcs]

    def implied(self, types: list[Type], moved: bool) -> list[str]:
        shown = not moved and any(isinstance(part, ClassT | DynT) for t in types for part in spread(t))
        return self.special if shown else [name for t in types for name in self.finalizers(t)]

    def overrides(self, callee: FnDef) -> list[str]:
        owner, _, method = callee.name.rpartition(".")
        if not callee.virtual:
            return [callee.name]
        names = [f"{name}.{method}" for name in family(self.prog.classes, DynT(owner))]
        return [name for name in names if name in self.prog.funcs]

    def changed_later(self, body: Body, at: Span) -> str | None:
        held = given_on(body, at)
        given = [
            (name, i + 1)
            for node in nodes(body)
            if isinstance(node, Call) and isinstance(node.callee, FnDef)
            for i, op in enumerate(node.args)
            if isinstance(op, Move) and op.place.local in held
            for name in self.overrides(node.callee)
        ]
        changer = next((name for name, i in given if name in self.bodies and changes_given(self.bodies[name], i)), None)
        if changer is not None and self.prog.funcs[changer].node.lineno < 1:
            return "use it only before this line: a copy would miss the changes made through the result"
        if changer is not None:
            named = shown_name(changer)
            return f"`{named}` changes it, which a copy would lose; return it there, or take it as `inout[...]`"
        names = [(body.locals[local].name or "$", local) for local in held]
        later = next((n for n, local in names if not n.startswith("$") and changes(body, local)), None)
        return None if later is None else f"`{later}` is changed, which a copy would lose; go on with `{later}`"

    def at(self, body: Body, node: Node) -> Effect:
        return self.union(self.callees(body, node))

    def stores_at(self, body: Body, node: Node) -> Effect:
        effect = self.at(body, node)
        stores, empties = self.stored(body, node)
        effect.include(Effect(set(), set(), stores, empties))
        return effect

    def captured_params(self) -> dict[str, Captured]:
        found: dict[str, Captured] = {}
        for value in self.values:
            for i, p in enumerate(self.prog.funcs[value.func].params, 1):
                if value.owned and p.captured and p.mode is Mode.INOUT:
                    found.setdefault(value.func, {})[i] = {(value.func, i)}
        pending = list(found)
        while pending:
            body = self.bodies.get(pending.pop())
            pending += [] if body is None else self.passed_on(body, found)
        return found

    def handed(self, body: Body) -> list[tuple[list[str], tuple[Operand, ...]]]:
        called = [run for node in nodes(body) for run in self.runs(body, node)]
        made = [rv for found in self.made[body.name].values() for rv in found]
        return [*called, *(([rv.func], rv.operands) for rv in made if rv.func is not None)]

    def passed_on(self, body: Body, found: dict[str, Captured]) -> list[str]:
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
        self, body: Body, place: Place, held: Captured, seen: frozenset[int] = frozenset()
    ) -> set[tuple[str, int]]:
        if place.local in seen or not set(place.projection) <= {Deref()}:
            return set()
        sources = self.lent_to(body, place)
        found = [self.holding(body, source, held, seen | {place.local}) for source in sources]
        return held.get(place.local, set()).union(*found)

    def entered_again(self, body: Body, node: Node) -> Captured:
        held = self.captured.get(body.name)
        if held is None or not isinstance(node, Call | Drop):
            return {}
        run = self.reached_calls(self.callees(body, node))
        again = {local: {(func, i) for func, i in params if func in run} for local, params in held.items()}
        return {local: found for local, found in again.items() if found}
