from collections.abc import Iterable, Sequence, Set
from dataclasses import dataclass
from functools import reduce
from operator import or_

from typethon.codegen.python_visits import Visits
from typethon.middle.function_names import starts
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.library import Libraries
from typethon.middle.program import DerivedFn, Func, Program
from typethon.middle.special import reached_types
from typethon.middle.types import AsyncIterT, BoxFnT, FnT, Kind, OpaqueT, Type
from typethon.mir.body import Body, Call, Node, node_operands
from typethon.mir.held_values import HeldValues, Leaves
from typethon.mir.lending import places_in
from typethon.mir.summaries import Effect, Summaries

WHOLE = "{&tt_py_whole, false, 0, 0}"
WORD = 64


def in_words(mask: int) -> str:
    words = [mask >> at & (1 << WORD) - 1 for at in range(0, mask.bit_length(), WORD)]
    return f"{{{{{', '.join(f'{word}u' for word in words)}}}}}"


def holds_alone(func: Func) -> bool:
    waits = func.generator or func.coroutine or isinstance(func.ret, AsyncIterT)
    return func.node.lineno < 1 and not waits and not func.lends


def leaving(libraries: Libraries, hosted: bool) -> Leaves:
    def leaves(body: Body, node: Node) -> bool:
        if isinstance(node, Call) and node.callee is Intrinsic.RUN_LOOP:
            return hosted
        if isinstance(node, Call) and isinstance(node.callee, DerivedFn):
            return node.callee.name in libraries.leaving
        given = places_in(node_operands(node)) if isinstance(node, Call) else []
        return any(isinstance(t := body.locals[local].ty, OpaqueT) and t.rules.open != "" for local in given)

    return leaves


def value_types(bodies: list[Body]) -> dict[str, Type]:
    return {d.name: d.ty for body in bodies if starts(body.name) for d in body.locals if d.name}


@dataclass(frozen=True)
class Apart:
    values: set[str]
    lenders: set[str]
    guarded: list[str]


class ModuleUses:
    def __init__(self, prog: Program, bodies: list[Body], libraries: Libraries) -> None:
        self.classes, self.hosted = prog.classes, prog.hosted
        self.visits = Visits(prog, bodies)
        self.values = value_types(bodies)
        self.summaries = Summaries(prog, bodies) if any(map(starts, prog.funcs)) else None
        changed = set() if self.summaries is None else self.summaries.changed
        self.on_loop = {
            name
            for name, held in self.values.items()
            if any(libraries.runs_on_loop(t) for t in reached_types(self.classes, held))
        }
        late = [self.effect(start).writes - given for start, given in prog.bundle.given.items()]
        self.numbers = {name: number for number, name in enumerate(sorted(changed.union(self.on_loop, *late)))}
        self.apart = self.kept_by_libraries(prog, bodies)
        self.bits = 0
        self.lent = self.lent_to_packages(libraries)

    def declared(self) -> list[str]:
        return [f"static Py_ssize_t tt_py_used[{len(self.numbers)}];"] if self.numbers else []

    def words(self) -> int:
        return len(self.numbers) // WORD + 1

    def effect(self, name: str) -> Effect:
        return Effect() if self.summaries is None else self.summaries.union([name])

    def calls_python(self, func: Func) -> bool:
        read = self.effect(func.name).reads
        held = [*(p.type for p in func.params), *(self.values[name] for name in read if name in self.values)]
        return any(isinstance(part, FnT | BoxFnT) for t in held for part in reached_types(self.classes, t))

    def kept_by_libraries(self, prog: Program, bodies: list[Body]) -> Apart:
        if self.summaries is None:
            return Apart(set(), set(), [])
        touching = {
            body.name: {d.text for d in body.locals if d.kind is Kind.GLOBAL and d.text in self.numbers}
            for body in bodies
            if not starts(body.name)
        }
        inner = [name for name in touching if holds_alone(prog.funcs[name])]
        kept = {value for name in inner for value in touching[name]}
        lenders = {name for name, values in touching.items() if values & kept} - set(inner)
        guarded = [at for at in inner if touching[at] or self.summaries.calls[at] & lenders]
        return Apart(kept, lenders, guarded)

    def lent_to_packages(self, libraries: Libraries) -> dict[int, str]:
        free = self.numbers.keys() - self.apart.values
        free -= set() if self.hosted else self.on_loop
        if self.summaries is None or not free:
            return {}
        held = HeldValues(self.summaries, leaving(libraries, self.hosted)).at_sites()
        self.bits = sum(1 << self.numbers[name] for name in free) if self.hosted else 0
        lent = {at: sum(1 << self.numbers[name] for name in free - names) for at, names in held.items()}
        self.bits = reduce(or_, lent.values(), self.bits)
        return {at: in_words(mask) for at, mask in lent.items() if mask}

    def guards(self) -> dict[str, str]:
        held = {name: self.listed(self.effect(name), self.apart.values) for name in self.apart.guarded}
        return {name: uses for name, uses in held.items() if uses}

    def holds_library(self, functions: Iterable[str]) -> bool:
        return self.summaries is not None and bool(self.summaries.reached_calls(functions) & self.apart.lenders)

    def around(self, functions: Iterable[str], lasting: bool = False) -> tuple[str, str]:
        given = "" if self.summaries is None else self.taken(self.summaries, list(functions))
        kept = "keep" if lasting and self.lent else "take"
        return (f"tt_py_{kept}{given}", f"tt_py_give{given};") if given else ("", "")

    def taken(self, summaries: Summaries, begun: list[str]) -> str:
        whole = self.holds_library(begun)
        among = self.numbers.keys() - (set() if whole else self.apart.values)
        return self.listed(summaries.union(begun), among, [WHOLE] if whole else [])

    def listed(self, effect: Effect, among: Set[str], first: Sequence[str] = ()) -> str:
        reached = [name for name in self.numbers if name in among and name in effect.reads | effect.writes]
        if not reached:
            return ""
        alone = effect.writes | self.on_loop
        flags = [self.flag(self.numbers[n], n in alone) for n in reached]
        return f"((const tt_py_use[]){{{', '.join([*first, *flags])}}}, {len(first) + len(flags)})"

    def flag(self, number: int, alone: bool) -> str:
        word, at = divmod(number, WORD)
        lent = 1 << at if self.bits >> number & 1 else 0
        return f"{{&tt_py_used[{number}], {str(alone).lower()}, {word}, {lent}u}}"
