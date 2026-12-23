import ast
from collections.abc import Callable, Container
from copy import copy
from dataclasses import dataclass, field
from typing import Protocol

from typethon.diagnostics.errors import Diagnostics, Mark, Span
from typethon.lowering.closures import Lifted
from typethon.middle.modes import Modes
from typethon.middle.program import FIELD_LOCAL, Func
from typethon.middle.types import Type
from typethon.syntax.walk import walk
from typethon.validate.syntax import Module


class Again(Exception):
    pass


@dataclass
class Choices:
    borrowing: set[str] = field(default_factory=set)
    owning: set[str] = field(default_factory=set)
    optional: dict[str, Type] = field(default_factory=dict)
    unstable: set[Span] = field(default_factory=set)
    loose: set[Span] = field(default_factory=set)
    strict: set[Span] = field(default_factory=set)
    changes: set[str] = field(default_factory=set)
    result: Type | None = None

    def borrows(self, name: str) -> bool:
        return name in self.borrowing - self.owning


def first_choices(func: str, modes: Modes) -> Choices:
    borrowing = {name for owner, name in modes.borrowing if owner == func and not name.startswith(FIELD_LOCAL)}
    return Choices(borrowing, {name for owner, name in modes.owning if owner == func})


class Facts(Protocol):
    choices: Choices
    module: Module
    checked: set[str]
    funcs: dict[str, Func]
    lifted: dict[str, Lifted]
    errors: Diagnostics
    lent_tables: set[int]


@dataclass
class Start:
    held: dict[str, object]
    checked: set[str]
    known: set[str]
    errors: Mark


def check_until_settled(facts: Facts, func: Func, check: Callable[[Func], None]) -> None:
    outer, facts.choices = facts.choices, first_choices(func.name, facts.module.modes)
    held = {name: copy(value) for name, value in vars(func).items() if name != "node"}
    start = Start(held, set(facts.checked), set(facts.funcs), facts.errors.mark())
    try:
        while not settles(func, check):
            undo(facts, func, start)
    finally:
        facts.choices = outer


def settles(func: Func, check: Callable[[Func], None]) -> bool:
    try:
        check(func)
    except Again:
        return False
    return True


def undo(facts: Facts, func: Func, start: Start) -> None:
    for name, value in start.held.items():
        setattr(func, name, copy(value))
    lifted = {name for name in facts.funcs.keys() - start.known if name in facts.lifted}
    broken = {name for name in facts.checked - start.checked if facts.funcs[name].node in facts.errors.broken}
    facts.checked -= lifted | broken
    for name in lifted:
        del facts.funcs[name]
    facts.errors.undo(start.errors)
    forget_nodes(vars(facts), facts.lent_tables, {node for s in func.node.body for node in walk(s)})


def tables_of(*parts: object) -> set[int]:
    return {id(held) for part in parts for held in vars(part).values()}


def forget_nodes(tables: dict[str, object], given: Container[int], nodes: set[ast.AST]) -> None:
    for held in tables.values():
        if isinstance(held, set) and id(held) not in given:
            held.difference_update(nodes)
        elif isinstance(held, dict) and id(held) not in given:
            for key in held.keys() & nodes:
                del held[key]
