from collections.abc import Iterable
from dataclasses import dataclass, field, replace

from typethon.middle.types import INT_MAX, INT_MIN
from typethon.mir.body import Local, Place

ROUNDS = 12
UNBOUNDED = 1 << 80
MAX_FACTS = 600
ELIMINATE_LIMIT = 64

Term = Local | Place | None
Atom = tuple[Term, int]
Fact = tuple[Term, Term, int]
Rows = dict[Term, dict[Term, int]]


@dataclass(frozen=True)
class Cmp:
    op: str
    left: Atom
    right: Atom

    def terms(self) -> tuple[Term, ...]:
        return (self.left[0], self.right[0])


@dataclass(frozen=True)
class Negation:
    local: Local

    def terms(self) -> tuple[Term, ...]:
        return (self.local,)


@dataclass(frozen=True)
class Guard:
    op: str
    operands: tuple[Atom, ...]

    def terms(self) -> tuple[Term, ...]:
        return tuple(term for term, _ in self.operands)

    def renamed(self, old: Term, new: Local) -> "Guard":
        return Guard(self.op, tuple((new if term == old else term, k) for term, k in self.operands))


@dataclass(frozen=True)
class Valid:
    local: Local
    items: Place

    def terms(self) -> tuple[Term, ...]:
        return (self.local, self.items)

    def renamed(self, old: Term, new: Local) -> "Valid":
        return Valid(new, self.items) if self.local == old else self


@dataclass(frozen=True)
class Origin:
    locals: tuple[Local, ...]
    items: Place

    def terms(self) -> tuple[Term, ...]:
        return (*self.locals, self.items)

    def without(self, term: Term) -> "Origin | None":
        if term == self.items:
            return None
        kept = tuple(local for local in self.locals if local != term)
        return replace(self, locals=kept) if kept else None


Cond = Cmp | Negation | Guard


def floor(term: Term) -> int:
    return 0 if term is None or isinstance(term, Place) else INT_MIN


def bridge(rows: Rows, ins: list[tuple[Term, int]], outs: dict[Term, int]) -> None:
    for a, c1 in ins:
        for b, c2 in outs.items():
            if a != b and c1 + c2 < rows[a].get(b, UNBOUNDED):
                rows[a][b] = c1 + c2


def eliminated(source: Rows, x: Term) -> Rows:
    outs = source.get(x, {})
    ins = [(a, row[x]) for a, row in source.items() if x in row]
    if not outs and not ins:
        return source
    rows = {a: row for a, row in source.items() if a != x}
    for a, _ in ins:
        rows[a] = {b: c for b, c in rows[a].items() if b != x}
    if len(ins) * len(outs) <= ELIMINATE_LIMIT:
        bridge(rows, ins, outs)
    return {a: row for a, row in rows.items() if row}


def shifted(source: Rows, x: Local, k: int) -> Rows:
    rows: Rows = {}
    for a, row in source.items():
        rows[a] = {b: c + k if a == x else c - k if b == x else c for b, c in row.items()}
    return rows


@dataclass(frozen=True)
class Facts:
    rows: Rows = field(default_factory=dict)
    conds: dict[Local, Cond] = field(default_factory=dict)
    holds: frozenset[Guard | Valid] = frozenset()
    origins: dict[Local, Origin] = field(default_factory=dict)
    splits: dict[Local, dict[int, Rows]] = field(default_factory=dict)
    changes: int = field(default=0, compare=False)

    def relax(self, dist: dict[Term, int], frontier: list[Term]) -> list[Term]:
        found: list[Term] = []
        for u in frontier:
            for v, c in self.rows.get(u, {}).items():
                if dist[u] + c < dist.get(v, UNBOUNDED):
                    dist[v] = dist[u] + c
                    found.append(v)
        return found

    def reach(self, dist: dict[Term, int], frontier: list[Term]) -> dict[Term, int]:
        for _ in range(ROUNDS):
            if not frontier:
                break
            frontier = self.relax(dist, frontier)
        return dist

    def bound(self, x: Term, y: Term) -> int:
        if x == y:
            return 0
        dist = self.reach({x: 0}, [x])
        top = min([dist.get(None, UNBOUNDED), *(d + INT_MAX for t, d in dist.items() if t is not None)])
        if top < dist.get(None, UNBOUNDED):
            dist[None] = top
            self.reach(dist, [None])
        return min(dist.get(y, UNBOUNDED), dist.get(None, UNBOUNDED) - floor(y))

    def diff(self, a: Atom, b: Atom) -> int:
        return self.bound(a[0], b[0]) + a[1] - b[1]

    def high(self, a: Atom) -> int:
        return self.diff(a, (None, 0))

    def low(self, a: Atom) -> int:
        return -self.diff((None, 0), a)

    def span(self, a: Atom) -> tuple[int, int]:
        return self.low(a), self.high(a)

    def size(self) -> int:
        return sum(len(row) for row in self.rows.values())

    def terms(self) -> set[Term]:
        found: set[Term] = set(self.rows)
        for row in self.rows.values():
            found.update(row)
        found.update(self.conds)
        found.update(self.origins)
        found.update(self.splits)
        for cases in self.splits.values():
            for rows in cases.values():
                found.update(rows)
                found.update(y for row in rows.values() for y in row)
        for pred in self.holds:
            found.update(pred.terms())
        return found

    def with_facts(self, items: Iterable[Fact]) -> "Facts":
        rows = dict(self.rows)
        copied: set[Term] = set()
        for x, y, c in items:
            if x == y or rows.get(x, {}).get(y, UNBOUNDED) <= c:
                continue
            if x not in copied:
                rows[x] = dict(rows.get(x, {}))
                copied.add(x)
            rows[x][y] = c
        return replace(self, rows=rows) if copied else self

    def interval(self, x: Local, lo: int, hi: int) -> "Facts":
        items: list[Fact] = []
        if hi < INT_MAX:
            items.append((x, None, hi))
        if lo > INT_MIN:
            items.append((None, x, -lo))
        return self.with_facts(items)

    def define(self, x: Local, y: Term, k: int) -> "Facts":
        items: list[Fact] = [(x, y, k), (y, x, -k)]
        if y is not None:
            items += [(x, b, c + k) for b, c in self.rows.get(y, {}).items() if b != x]
            items += [(a, x, row[y] - k) for a, row in self.rows.items() if y in row and a != x]
        return self.with_facts(items)

    def assume(self, a: Atom, b: Atom, c: int) -> "Facts | None":
        x, y, k = a[0], b[0], c - a[1] + b[1]
        if x == y:
            return self if k >= 0 else None
        if self.bound(y, x) + k < 0:
            return None
        return self.with_facts([(x, y, k)])

    def forget_meta(self, x: Term) -> "Facts":
        conds = {v: c for v, c in self.conds.items() if v != x and x not in c.terms()}
        holds = frozenset(pred for pred in self.holds if x not in pred.terms())
        origins: dict[Local, Origin] = {}
        for v, origin in self.origins.items():
            kept = origin.without(x)
            if v != x and kept is not None:
                origins[v] = kept
        splits = {v: {w: eliminated(r, x) for w, r in cases.items()} for v, cases in self.splits.items() if v != x}
        return replace(self, conds=conds, holds=holds, origins=origins, splits=splits)

    def equal(self, x: Term) -> list[Term]:
        near = self.rows.get(x, {}).items()
        return [y for y, c in near if c <= 0 and self.rows.get(y, {}).get(x, UNBOUNDED) <= 0]

    def twins(self, x: Term) -> list[Local]:
        return [y for y in self.equal(x) if isinstance(y, int)]

    def mentions(self, x: Term) -> bool:
        if x in self.rows or x in self.conds or x in self.origins or x in self.splits:
            return True
        tables = [self.rows, *(rows for cases in self.splits.values() for rows in cases.values())]
        if any(x in rows or any(x in row for row in rows.values()) for rows in tables):
            return True
        named = [*self.conds.values(), *self.origins.values(), *self.holds]
        return any(x in part.terms() for part in named)

    def forget(self, x: Term) -> "Facts":
        if not self.mentions(x):
            return self
        gone = replace(self.forget_meta(x), rows=eliminated(self.rows, x))
        for twin in self.twins(x)[:1] if isinstance(x, int) else []:
            moved = {pred.renamed(x, twin) for pred in self.holds if x in pred.terms()}
            gone = replace(gone, holds=gone.holds | {pred for pred in moved if x not in pred.terms()})
        return gone if gone.size() <= MAX_FACTS else Facts()

    def shift(self, x: Local, k: int) -> "Facts":
        return replace(self.forget_meta(x), rows=shifted(self.rows, x, k))

    def meet(self, rows: Rows) -> "Facts":
        return self.with_facts((x, y, c) for x, row in rows.items() for y, c in row.items())

    def definite(self) -> dict[Local, int]:
        found: dict[Local, int] = {}
        lows = self.rows.get(None, {})
        for v, row in self.rows.items():
            if isinstance(v, int) and None in row and v in lows and row[None] == -lows[v] and row[None] in (0, 1):
                found[v] = row[None]
        return found

    def join(self, other: "Facts", wide: bool) -> "Facts":
        rows: Rows = {}
        for x, row in self.rows.items():
            theirs = other.rows.get(x, {})
            kept = {y: max(c, theirs[y]) for y, c in row.items() if y in theirs and (not wide or theirs[y] <= c)}
            if kept:
                rows[x] = kept
        conds = {v: c for v, c in self.conds.items() if other.conds.get(v) == c}
        origins = {v: o for v, o in self.origins.items() if other.origins.get(v) == o}
        return Facts(rows, conds, self.holds & other.holds, origins)
