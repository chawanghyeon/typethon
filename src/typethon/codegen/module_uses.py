from collections.abc import Iterable

from typethon.middle.program import INIT, Program
from typethon.mir.body import Body
from typethon.mir.summaries import Summaries


class ModuleUses:
    def __init__(self, prog: Program, bodies: list[Body]) -> None:
        self.summaries = Summaries(prog, bodies) if INIT in prog.funcs else None
        changed = set() if self.summaries is None else self.summaries.changed
        self.numbers = {name: number for number, name in enumerate(sorted(changed))}

    def declared(self) -> list[str]:
        return [f"static Py_ssize_t tt_py_used[{len(self.numbers)}];"] if self.numbers else []

    def around(self, functions: Iterable[str]) -> tuple[str, str]:
        if self.summaries is None:
            return "", ""
        effect = self.summaries.union(functions)
        reached = [name for name in self.numbers if name in effect.reads | effect.writes]
        if not reached:
            return "", ""
        flags = [f"{{&tt_py_used[{self.numbers[n]}], {str(n in effect.writes).lower()}}}" for n in reached]
        given = f"((const tt_py_use[]){{{', '.join(flags)}}}, {len(flags)})"
        return f"tt_py_take{given}", f"tt_py_give{given};"
