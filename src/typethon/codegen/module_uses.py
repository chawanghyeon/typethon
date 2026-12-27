from collections.abc import Iterable

from typethon.codegen.python_visits import Visits
from typethon.middle.library import Libraries
from typethon.middle.program import Func, Program, starts
from typethon.middle.special import reached_types
from typethon.middle.types import BoxFnT, FnT
from typethon.mir.body import Body
from typethon.mir.summaries import Effect, Summaries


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

    def declared(self) -> list[str]:
        return [f"static Py_ssize_t tt_py_used[{len(self.numbers)}];"] if self.numbers else []

    def effect(self, name: str) -> Effect:
        return Effect() if self.summaries is None else self.summaries.union([name])

    def calls_python(self, func: Func) -> bool:
        read = self.effect(func.name).reads
        held = [*(p.type for p in func.params), *(self.values[name] for name in read if name in self.values)]
        return any(isinstance(part, FnT | BoxFnT) for t in held for part in reached_types(self.classes, t))

    def around(self, functions: Iterable[str]) -> tuple[str, str]:
        if self.summaries is None:
            return "", ""
        effect = self.summaries.union(functions)
        reached = [name for name in self.numbers if name in effect.reads | effect.writes]
        if not reached:
            return "", ""
        alone = effect.writes | self.on_loop
        flags = [f"{{&tt_py_used[{self.numbers[n]}], {str(n in alone).lower()}}}" for n in reached]
        given = f"((const tt_py_use[]){{{', '.join(flags)}}}, {len(flags)})"
        return f"tt_py_take{given}", f"tt_py_give{given};"
