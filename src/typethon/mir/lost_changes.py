from collections.abc import Iterator
from dataclasses import dataclass, replace

from typethon.diagnostics.errors import Span
from typethon.middle.function_names import shown_name
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import FnDef
from typethon.middle.special import family, reached_types
from typethon.middle.types import (
    JSONV,
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    DictT,
    DynT,
    FnT,
    IterT,
    Kind,
    ListT,
    TaskT,
    Type,
    immutable,
)
from typethon.mir.body import (
    Aggregate,
    Assign,
    Await,
    Body,
    Call,
    Copy,
    Deref,
    Downcast,
    Lookup,
    Move,
    Node,
    Place,
    Ref,
    RefKind,
    Yield,
    assigns,
    node_operands,
    place_type,
    projected,
    successors,
)
from typethon.mir.loans import Loan
from typethon.mir.summaries import Summaries

Point = tuple[int, int]
CARRIERS = (IterT, CoroT, ClosureT, FnT, BoxFnT, TaskT)
ENTRY: Point = (0, -1)
KEPT = "read it from the object that keeps it"


@dataclass(frozen=True)
class Held:
    body: str
    local: int
    since: Point
    inside: bool = False
    around: bool = False
    outward: bool = False
    away: bool = False
    left: Point | None = None


def node_at(body: Body, at: Point) -> Node:
    block = body.blocks[at[0]]
    return block.statements[at[1]] if at[1] < len(block.statements) else block.terminator


def points(body: Body) -> Iterator[Point]:
    return ((b, i) for b, block in enumerate(body.blocks) for i in range(len(block.statements) + 1))


def following(body: Body, at: Point) -> list[Point]:
    block = body.blocks[at[0]]
    return [(at[0], at[1] + 1)] if at[1] < len(block.statements) else [(b, 0) for b in successors(block.terminator)]


def later(body: Body, held: Held) -> Iterator[Point]:
    pending, seen = [(0, 0)] if held.since == ENTRY else following(body, held.since), set[Point]()
    while pending:
        at = pending.pop()
        if at in seen:
            continue
        seen.add(at)
        yield at
        pending += [] if node_at(body, at).defined == held.local else following(body, at)


def crosses(a: Type, b: Type) -> bool:
    return a == JSONV and isinstance(b, ListT | DictT)


def steps_in(place: Place) -> list[int]:
    return [i for i, step in enumerate(place.projection) if not isinstance(step, Deref | Downcast)]


def puts_in(node: Call) -> bool:
    return not isinstance(node.callee, FnDef) and node.callee is not Intrinsic.SWAP


class LostChanges:
    def __init__(self, summaries: Summaries, t: Type) -> None:
        self.summaries, self.t = summaries, t
        self.classes, self.fields = summaries.prog.classes, summaries.fields
        self.names = set(family(self.classes, t)) if isinstance(t, ClassT | DynT) else set[str]()
        self.pending: list[Held] = []
        self.seen: set[Held] = set()
        self.unseen: str | None = None
        self.escaped = False

    def same(self, t: Type) -> bool:
        related = isinstance(t, ClassT | DynT) and not self.names.isdisjoint(family(self.classes, t))
        return related or t == self.t or crosses(t, self.t) or crosses(self.t, t)

    def can_hold(self, t: Type) -> bool:
        return any(isinstance(part, CARRIERS) or self.same(part) for part in reached_types(self.classes, t))

    def add(self, held: Held) -> None:
        body = self.summaries.bodies[held.body]
        if held in self.seen or immutable(body.locals[held.local].ty):
            return
        self.seen.add(held)
        self.pending.append(held)

    def give(self, near: Held, place: Place, at: Point, around: bool = False) -> None:
        body = self.summaries.bodies[near.body]
        work, known = [place.local], set[int]()
        while work:
            local = work.pop()
            if local in known:
                continue
            known.add(local)
            self.add(replace(near, local=local, since=at, inside=False, around=around))
            borrowed = [s.rvalue.place.local for s in assigns(body) if s.defined == local and isinstance(s.rvalue, Ref)]
            work += borrowed if body.locals[local].ref is not None else []

    def beneath(self, body: Body, place: Place, held: Held, whole: bool) -> bool:
        deep = steps_in(place)
        first = min(deep, default=len(place.projection)) + 1 if held.around else 0
        ends = range(first, len(place.projection) + 1 if whole else max(deep, default=-1) + 1)
        root = body.locals[place.local].ty
        return held.inside or any(
            self.same(projected(root, Place(place.local, place.projection[:n]), self.fields)) for n in ends
        )

    def change(self) -> tuple[Held, Point] | None:
        while self.pending:
            held = self.pending.pop()
            body = self.summaries.bodies[held.body]
            at = next((at for at in later(body, held) if self.changes(body, node_at(body, at), held, at)), None)
            if at is not None:
                return held, at
            self.climb(body, held)
            self.enter_global(body, held)
        return None

    def read_after(self, body: Body, at: Point | None) -> bool:
        if self.escaped or at is None:
            return self.escaped
        kept = {held.local for held in self.seen if held.body == body.name and not held.away}
        return any(
            local in node_at(body, point).uses for local in kept for point in later(body, Held(body.name, local, at))
        )

    def changes(self, body: Body, node: Node, held: Held, at: Point) -> bool:
        if isinstance(node, Assign):
            return self.assigned(body, node, held, at)
        if isinstance(node, Call):
            return any(
                self.passed(body, node, i, held, at)
                for i, op in enumerate(node.args)
                if isinstance(op, Copy | Move) and op.place.local == held.local
            )
        if isinstance(node, Await) and node.future.local == held.local and node.destination is not None:
            self.give(held, node.destination, at)
        if isinstance(node, Yield) and isinstance(node.value, Move) and node.value.place.local == held.local:
            self.give(held, Place(0), at)
        return False

    def assigned(self, body: Body, node: Assign, held: Held, at: Point) -> bool:
        if node.place.local == held.local and node.place.projection and self.beneath(body, node.place, held, False):
            return True
        rv = node.rvalue
        if isinstance(rv, Ref | Lookup):
            if rv.place.local == held.local:
                self.taken(body, rv.place, node.place, held, at)
            return False
        for i, op in enumerate(node_operands(node)):
            if isinstance(op, Copy | Move) and op.place.local == held.local:
                self.taken(body, op.place, node.place, held, at)
                if isinstance(rv, Aggregate) and rv.func is not None and self.enter(rv.func, i + 1, held, at):
                    return True
        return False

    def taken(self, body: Body, source: Place, dest: Place, held: Held, at: Point) -> None:
        if self.beneath(body, source, held, False):
            self.add(replace(held, local=dest.local, since=at, inside=not dest.projection, around=False))
        elif self.can_hold(place_type(body, source, self.fields)):
            self.give(held, dest, at, held.around and not steps_in(source))

    def passed(self, body: Body, node: Call, index: int, held: Held, at: Point) -> bool:
        op = node.args[index]
        ref = body.locals[held.local].ref
        if not isinstance(op, Copy | Move):
            return False
        if isinstance(node.callee, FnDef):
            given = replace(held, around=held.around and not steps_in(op.place))
            if any(self.enter(name, index + 1, given, at) for name in self.summaries.overrides(node.callee)):
                return True
        if ref is RefKind.SHARED:
            self.read_into(body, node, held, at)
            return False
        inside = self.beneath(body, op.place, held, node.callee is not Intrinsic.SWAP)
        if not isinstance(node.callee, FnDef) and ref is RefKind.MUT and inside:
            return True
        others = [a.place for a in node.args if isinstance(a, Copy | Move) and a is not op]
        kept = [p for p in others if body.locals[p.local].ref is RefKind.MUT]
        for place in [*kept, *([] if node.destination is None else [node.destination])]:
            if self.can_hold(place_type(body, place, self.fields)):
                self.give(held, place, at, place in kept and puts_in(node))
        return False

    def read_into(self, body: Body, node: Call, held: Held, at: Point) -> None:
        place = None if isinstance(node.callee, FnDef) or node.callee is Intrinsic.DEEPCOPY else node.destination
        if place is not None and self.can_hold(place_type(body, place, self.fields)):
            self.give(held, place, at)

    def enter(self, name: str, param: int, held: Held, at: Point) -> bool:
        if name not in self.summaries.bodies:
            self.unseen = name
            return True
        left = held.left if held.away or held.left is not None else at
        self.add(Held(name, param, ENTRY, held.inside, held.around, away=held.away, left=left))
        return False

    def climb(self, body: Body, held: Held) -> None:
        shared = 0 < held.local <= body.arg_count and body.locals[held.local].ref is not None
        if not held.outward or not (shared or held.local == 0):
            return
        self.escaped = True
        for caller in self.summaries.bodies.values():
            for at in points(caller):
                node = node_at(caller, at)
                if isinstance(node, Call) and isinstance(node.callee, FnDef):
                    if body.name in self.summaries.overrides(node.callee):
                        given = node.destination if held.local == 0 else operand_place(node, held.local - 1)
                        near = Held(caller.name, 0, at, outward=True, away=True)
                        self.give(near, given, at) if given is not None else None

    def enter_global(self, body: Body, held: Held) -> None:
        decl = body.locals[held.local]
        if decl.kind is not Kind.GLOBAL:
            return
        self.escaped = True
        for other in self.summaries.bodies.values():
            for i, d in enumerate(other.locals):
                if d.kind is Kind.GLOBAL and d.text == decl.text:
                    self.add(Held(other.name, i, ENTRY, away=True))


def operand_place(node: Call, index: int) -> Place | None:
    op = node.args[index] if index < len(node.args) else None
    return op.place if isinstance(op, Copy | Move) else None


def handed_over(body: Body, at: Span) -> tuple[Point, Move] | None:
    found = [
        (point, op)
        for point in points(body)
        for op in node_operands(node_at(body, point))
        if isinstance(op, Move) and op.span == at
    ]
    return found[0] if found else None


def told(search: LostChanges, body: Body, source: int, found: Held) -> str:
    summaries, changer = search.summaries, search.summaries.bodies[found.body]
    if search.unseen is not None:
        return f"correct the errors in `{shown_name(search.unseen)}` first, which may change it"
    name, kept = changer.locals[found.local].text, changer.locals[found.local].ty
    if changer is body and found.local == source:
        return f"`{name}` is changed after this, which a copy would not show; change it first"
    if changer is body:
        advice = f"go on with `{name}`" if changer.locals[found.local].name and search.same(kept) else KEPT
        return f"`{name}` is changed, which a copy would lose; {advice}"
    if summaries.prog.funcs[changer.name].node.lineno < 1:
        return "use it only before this line: a copy would miss the changes made through the result"
    given = 0 < found.local <= changer.arg_count and search.same(changer.locals[found.local].ty)
    advice = "return it there, or take it as `inout[...]`" if given else KEPT
    return f"`{shown_name(changer.name)}` changes it, which a copy would lose; {advice}"


def seen_at(body: Body, held: Held, where: Point) -> Point | None:
    return held.left if held.body != body.name or held.away else where


def takers(body: Body, place: Place) -> list[Node]:
    nodes = [node_at(body, p) for p in points(body)]
    return [n for n in nodes if any(isinstance(op, Move) and op.place == place for op in node_operands(n))]


def poured(summaries: Summaries, body: Body, place: Place, t: Type) -> bool:
    for n in takers(body, place):
        if isinstance(n, Assign) and not n.place.projection and body.locals[n.place.local].name is None:
            return poured(summaries, body, n.place, t)
        if isinstance(n, Call) and not isinstance(n.callee, FnDef):
            others = [a.place for a in n.args if isinstance(a, Copy | Move)]
            changed = [p for p in others if body.locals[p.local].ref is RefKind.MUT]
            if any(place_type(body, p, summaries.fields) == t for p in changed):
                return True
    return False


def lost_change(summaries: Summaries, body: Body, at: Span) -> str | None:
    given = handed_over(body, at)
    if given is None:
        return None
    point, op = given
    t, around = place_type(body, op.place, summaries.fields), False
    if isinstance(t, ListT | DictT) and poured(summaries, body, op.place, t):
        t, around = t.elem if isinstance(t, ListT) else t.value, True
    source = Held(body.name, op.place.local, point, around=around, outward=True)
    kept, own = LostChanges(summaries, t), LostChanges(summaries, t)
    first = (source, point) if kept.changes(body, node_at(body, point), source, point) else kept.change()
    if first is not None:
        return told(kept, body, op.place.local, first[0])
    own.give(source, Place(op.place.local), point, around)
    found = own.change()
    if found is None:
        return None
    return told(own, body, op.place.local, found[0]) if kept.read_after(body, seen_at(body, *found)) else None


def items_change(summaries: Summaries, body: Body, view: int, sources: set[str]) -> bool:
    t, made = body.locals[view].ty, [p for p in points(body) if node_at(body, p).written == Place(view)]
    roots = [i for name in sources for i, d in enumerate(body.locals) if d.name == name]
    if not isinstance(t, ListT | DictT) or len(made) != 1 or len(roots) < len(sources):
        return True
    item = t.elem if isinstance(t, ListT) else t.value
    kept, own = LostChanges(summaries, item), LostChanges(summaries, item)
    kept.add(Held(body.name, view, made[0], outward=True, around=True))
    if kept.change() is not None:
        return True
    for root in roots:
        own.give(Held(body.name, root, made[0], outward=True), Place(root), made[0], around=True)
    found = own.change()
    return found is not None and kept.read_after(body, seen_at(body, *found))


def point_of(body: Body, at: Span) -> Point | None:
    placed = (Assign, Call, Await)
    return next((p for p in points(body) if isinstance(n := node_at(body, p), placed) and n.span == at), None)


def lent_from(body: Body, root: int, apart: int) -> set[int]:
    found = {root}
    while (
        grown := {
            s.place.local
            for s in assigns(body)
            if isinstance(s.rvalue, Ref | Lookup) and s.rvalue.place.local in found and s.place.local != apart
        }
        - found
    ):
        found |= grown
    return found


def read_beside(body: Body, name: str, view: int, at: Span) -> bool:
    root = next((i for i, d in enumerate(body.locals) if d.name == name), None)
    point = point_of(body, at)
    if root is None or point is None or body.locals[root].kind is not Kind.LOCAL or body.locals[root].ref is not None:
        return True
    return any(
        local in node_at(body, p).uses
        for local in lent_from(body, root, view)
        for p in later(body, Held(body.name, local, point))
    )


def changed_in_call(summaries: Summaries, body: Body, loan: Loan) -> bool:
    call = next((p for p in points(body) if getattr(node_at(body, p), "id", None) == loan.call), None)
    made = [p for p in points(body) if node_at(body, p).written == Place(loan.holder)]
    if call is None or not made:
        return True
    search = LostChanges(summaries, place_type(body, loan.place, summaries.fields))
    source = Held(body.name, loan.place.local, made[0], outward=True)
    search.give(source, Place(loan.place.local), made[0])
    within = {call}.union(
        p for p in later(body, source) if any(q == call for q in later(body, replace(source, since=p)))
    )
    found = search.change()
    if found is None:
        return False
    at = seen_at(body, *found)
    return at is None or at in within
