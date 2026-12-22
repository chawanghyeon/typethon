from dataclasses import dataclass, field

from typethon.program import Param, Program
from typethon.special import CHANGING, SPECIAL, family
from typethon.types import DynT, Mode


@dataclass
class Modes:
    inferred: dict[tuple[str, str], Mode] = field(default_factory=dict)

    def of(self, func: str, param: str, written: Mode) -> Mode:
        return self.inferred.get((func, param), written) if written is Mode.READ else written

    def learn(self, wanted: dict[tuple[str, str], Mode], prog: Program) -> bool:
        before = dict(self.inferred)
        for (func, name), mode in wanted.items():
            param = next((p for p in prog.funcs[func].params if p.name == name), None)
            if param is not None and self.may_take(func, param, mode):
                for related in relatives(func, prog):
                    self.inferred[related, name] = mode
        return self.inferred != before

    def may_take(self, func: str, param: Param, mode: Mode) -> bool:
        method = func.rpartition(".")[2]
        if method in SPECIAL and method not in CHANGING:
            return False
        if mode is Mode.INOUT:
            return param.default is None and param.mode is Mode.READ
        return param.mode is Mode.READ or (func, param.name) in self.inferred


def relatives(func: str, prog: Program) -> list[str]:
    owner, _, method = func.rpartition(".")
    if owner not in prog.classes:
        return [func]
    root = owner
    while (base := prog.classes[root].base) is not None and f"{base}.{method}" in prog.funcs:
        root = base
    return [f"{name}.{method}" for name in family(prog.classes, DynT(root)) if f"{name}.{method}" in prog.funcs]
