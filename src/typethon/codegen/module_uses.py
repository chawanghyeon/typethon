from collections.abc import Iterable, Sequence, Set
from dataclasses import dataclass

from typethon.codegen.python_visits import Visits
from typethon.middle.function_names import starts
from typethon.middle.library import Libraries
from typethon.middle.program import Func, Program
from typethon.middle.special import reached_types
from typethon.middle.types import AsyncIterT, BoxFnT, FnT, Kind
from typethon.mir.body import Body
from typethon.mir.summaries import Effect, Summaries

WHOLE = "{&tt_py_whole, false}"


def holds_alone(func: Func) -> bool:
    waits = func.generator or func.coroutine or isinstance(func.ret, AsyncIterT)
    return func.node.lineno < 1 and not waits and not func.lends


@dataclass(frozen=True)
class Apart:
    values: set[str]
    lenders: set[str]
    guarded: list[str]


class ModuleUses:
    def __init__(self, prog: Program, bodies: list[Body], libraries: Libraries) -> None:
        self.classes = prog.classes
        self.visits = Visits(prog, bodies)
        self.values = {d.name: d.ty for body in bodies if starts(body.name) for d in body.locals if d.name}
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

    def declared(self) -> list[str]:
        return [f"static Py_ssize_t tt_py_used[{len(self.numbers)}];"] if self.numbers else []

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

    def guards(self) -> dict[str, str]:
        held = {name: self.listed(self.effect(name), self.apart.values) for name in self.apart.guarded}
        return {name: uses for name, uses in held.items() if uses}

    def holds_library(self, functions: Iterable[str]) -> bool:
        return self.summaries is not None and bool(self.summaries.reached_calls(functions) & self.apart.lenders)

    def around(self, functions: Iterable[str]) -> tuple[str, str]:
        if self.summaries is None:
            return "", ""
        begun = list(functions)
        whole = self.holds_library(begun)
        among = self.numbers.keys() - (set() if whole else self.apart.values)
        given = self.listed(self.summaries.union(begun), among, [WHOLE] if whole else [])
        return (f"tt_py_take{given}", f"tt_py_give{given};") if given else ("", "")

    def listed(self, effect: Effect, among: Set[str], first: Sequence[str] = ()) -> str:
        reached = [name for name in self.numbers if name in among and name in effect.reads | effect.writes]
        if not reached:
            return ""
        alone = effect.writes | self.on_loop
        flags = [f"{{&tt_py_used[{self.numbers[n]}], {str(n in alone).lower()}}}" for n in reached]
        return f"((const tt_py_use[]){{{', '.join([*first, *flags])}}}, {len(first) + len(flags)})"
