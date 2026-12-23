import ast
from dataclasses import dataclass, field

from typethon.diagnostics.errors import CHANGING_COPY, Span, span_of
from typethon.middle.program import INIT, Func, Program, RefMode
from typethon.middle.special import SPECIAL, family
from typethon.middle.types import DynT, Mode, Type
from typethon.middle.web_model import hook_names
from typethon.syntax.walk import copied

KEPT = SPECIAL.keys() - {"__getitem__", "__call__"}
Site = tuple[str, Span]
Slot = tuple[str, str]


@dataclass
class Wanted:
    modes: dict[tuple[str, str], Mode] = field(default_factory=dict)
    lending: set[str] = field(default_factory=set)
    changing: dict[Site, str] = field(default_factory=dict)
    refused: set[str] = field(default_factory=set)
    failed: set[str] = field(default_factory=set)
    borrowing: set[tuple[str, str]] = field(default_factory=set)
    owning: set[tuple[str, str]] = field(default_factory=set)
    reread: set[Span] = field(default_factory=set)
    broken: set[str] = field(default_factory=set)

    def add(self, other: "Wanted") -> None:
        for name in vars(self):
            mine, more = getattr(self, name), getattr(other, name)
            mine.update(more)


@dataclass
class Modes:
    inferred: dict[tuple[str, str], Mode] = field(default_factory=dict)
    lending: set[str] = field(default_factory=set)
    viewing: set[str] = field(default_factory=set)
    refused: set[str] = field(default_factory=set)
    changing: dict[Site, str] = field(default_factory=dict)
    fixed: set[str] = field(default_factory=set)
    borrowing: set[tuple[str, str]] = field(default_factory=set)
    owning: set[tuple[str, str]] = field(default_factory=set)
    reread: set[Span] = field(default_factory=set)
    moved: set[Span] = field(default_factory=set)
    reshaped: set[str] = field(default_factory=set)
    returns: dict[str, Type] = field(default_factory=dict)
    widened: list[str] = field(default_factory=list)
    functions: set[tuple[str, str]] = field(default_factory=set)
    keyed: dict[Span, str] = field(default_factory=dict)
    tables: dict[str, Type] = field(default_factory=dict)
    arguments: dict[tuple[str, str], Type] = field(default_factory=dict)
    relying: dict[str, str] = field(default_factory=dict)

    def widen(self, func: str, t: Type) -> None:
        self.returns[func] = t
        self.widened.append(func)

    def lent_by(self, func: str) -> RefMode:
        if func.replace(CHANGING_COPY, "") in self.refused:
            return RefMode.NEVER
        if CHANGING_COPY in func:
            return RefMode.CHANGE
        if func not in self.lending:
            return RefMode.NEVER
        return RefMode.FIXED if written_name(func) in self.fixed else RefMode.READ

    def lends_some(self, generic: Func) -> bool:
        return any(name.startswith(f"{generic.name}(") for name in self.lending) or CHANGING_COPY in generic.name

    def refuse(self, func: str) -> None:
        if CHANGING_COPY in func:
            self.fixed.add(written_name(func))
        else:
            self.refused.add(func)

    def add_copies(self, tree: ast.Module) -> None:
        wanted = {written_name(func) for func in self.changing.values()} - self.fixed
        if wanted:
            tree.body = with_copies(tree.body, "", wanted)
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    node.body = with_copies(node.body, f"{node.name}.", wanted)

    def of(self, func: str, param: str, written: Mode) -> Mode:
        return self.inferred.get((func, param), written) if written is Mode.READ else written

    def learn(self, wanted: Wanted, prog: Program) -> bool:
        before = self.state()
        for func in wanted.refused:
            self.refuse(func)
        self.lending |= {func for func in wanted.lending if self.may_lend(func, prog)}
        self.changing |= {site: func for site, func in wanted.changing.items() if written_name(func) not in self.fixed}
        for func in [name for name in self.viewing if not self.may_lend(name, prog)]:
            self.refuse(func)
        hooks = {name for m in prog.models.values() for name in hook_names(m)}
        for func in [name for name in self.lending if name in hooks or not self.may_lend(name, prog)]:
            self.refuse(func)
        self.reread |= wanted.reread
        for func, name in wanted.borrowing:
            self.borrowing |= slots(prog.funcs[func], name)
        for func, name in wanted.owning:
            self.owning |= slots(prog.funcs[func], name) & self.borrowing
        self.inferred |= wanted.modes
        self.lend_on()
        if self.state() == before:
            broken = [prog.funcs[func].node for func in wanted.broken]
            self.moved |= {span for span in self.reread if any(holds(node, span) for node in broken)}
            self.fixed |= {
                written_name(func)
                for func in wanted.failed
                if CHANGING_COPY in func and func.replace(CHANGING_COPY, "") not in wanted.failed
            }
            self.changing = {site: func for site, func in self.changing.items() if written_name(func) not in self.fixed}
        return self.state() != before

    def rely(self, func: str, lender: str | None) -> None:
        self.refuse(func)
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
        return func in self.viewing and func.replace(CHANGING_COPY, "") not in self.refused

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


def holds(node: ast.AST, span: Span) -> bool:
    outer = span_of(node)
    return outer.line <= span.line and span.end_line <= outer.end_line


def slots(func: Func, name: str) -> set[tuple[str, str]]:
    return {(func.name, key) for key, var in func.vars.items() if var.name == name}


def written_name(func: str) -> str:
    owner, _, name = func.partition("(")[0].replace(CHANGING_COPY, "").rpartition(".")
    return f"{owner.partition('[')[0]}.{name}" if owner else name


def with_copies(body: list[ast.stmt], owner: str, wanted: set[str]) -> list[ast.stmt]:
    made: list[ast.stmt] = []
    for node in body:
        made.append(node)
        if isinstance(node, ast.FunctionDef) and f"{owner}{node.name}" in wanted:
            changing = copied(node)
            changing.name += CHANGING_COPY
            made.append(changing)
    return made


def relatives(func: str, prog: Program) -> list[str]:
    owner, _, method = func.rpartition(".")
    if owner not in prog.classes:
        return [func]
    root = owner
    while (base := prog.classes[root].base) is not None and f"{base}.{method}" in prog.funcs:
        root = base
    return [f"{name}.{method}" for name in family(prog.classes, DynT(root)) if f"{name}.{method}" in prog.funcs]
