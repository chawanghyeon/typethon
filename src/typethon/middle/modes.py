from dataclasses import dataclass, field

from typethon.middle.contracts import relatives
from typethon.middle.program import INIT, Func, Program
from typethon.middle.special import SPECIAL
from typethon.middle.web_model import hook_names

KEPT = SPECIAL.keys() - {"__getitem__", "__call__"}


@dataclass
class Wanted:
    lending: set[str] = field(default_factory=set)
    refused: set[str] = field(default_factory=set)

    def add(self, other: "Wanted") -> None:
        self.lending |= other.lending
        self.refused |= other.refused


@dataclass
class Modes:
    lending: set[str] = field(default_factory=set)
    viewing: set[str] = field(default_factory=set)
    refused: set[str] = field(default_factory=set)
    relying: dict[str, str] = field(default_factory=dict)

    def lends(self, func: str) -> bool:
        return func in self.lending - self.refused

    def lends_some(self, generic: Func) -> bool:
        return any(name.startswith(f"{generic.name}(") for name in self.lending)

    def learn(self, wanted: Wanted, prog: Program) -> bool:
        before = self.state()
        self.refused |= wanted.refused
        self.lending |= {func for func in wanted.lending if self.may_lend(func, prog)}
        self.refused |= {name for name in self.viewing if not self.may_lend(name, prog)}
        hooks = {name for m in prog.models.values() for name in hook_names(m)}
        self.refused |= {name for name in self.lending if name in hooks or not self.may_lend(name, prog)}
        self.lend_on()
        return self.state() != before

    def refuse(self, func: Func) -> bool:
        self.refused |= set() if func.borrows else {func.name}
        return not func.borrows

    def rely(self, func: str, lender: str | None) -> None:
        self.refused.add(func)
        if lender is not None and lender not in self.lending:
            self.relying[func] = lender

    def lend_on(self) -> None:
        for func in [name for name, lender in self.relying.items() if lender in self.lending - self.refused]:
            del self.relying[func]
            self.refused.discard(func)

    def state(self) -> list[object]:
        return [type(held)(held) for held in vars(self).values()]

    def request(self, func: Func) -> bool:
        if func.name in self.refused or func.name in self.lending or func.generator:
            return False
        self.lending.add(func.name)
        return True

    def views(self, func: str) -> bool:
        return func in self.viewing - self.refused

    def view(self, func: Func) -> bool:
        method = func.name.rpartition(".")[2]
        special = method in SPECIAL or func.decorator == "property"
        if func.name in self.viewing | self.refused or func.generator or func.name == INIT or special:
            return False
        self.viewing.add(func.name)
        return True

    @property
    def size(self) -> int:
        return sum(len(held) for held in vars(self).values())

    def may_lend(self, name: str, prog: Program) -> bool:
        func = prog.funcs.get(name)
        if func is None:
            return True
        plain = not (func.generator or (func.receiver and len(relatives(name, prog)) > 1))
        method = name.rpartition(".")[2]
        return plain and name != INIT and method not in KEPT
