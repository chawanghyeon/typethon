from collections.abc import Callable
from typing import Self

from typethon import inout, own

__all__ = [
    "Entry",
    "EntryOf",
    "State",
    "changed_context",
    "copied_context",
    "has_context",
    "next_number",
    "on_switch",
    "running_context",
    "switched",
]


class Entry:
    def is_entry(self) -> bool:
        return True


class EntryOf[T](Entry):
    def __init__(self, value: own[T]) -> None:
        self.spot: Raw[T] = raw_new(1)
        raw_put(self.spot, 0, value)

    def __del__(self: inout[Self]) -> None:
        raw_drop(self.spot, 0)
        raw_free(self.spot)


class State:
    def __init__(self, number: int) -> None:
        self.number: int = number
        self.is_entered: bool = False
        self.values: dict[int, Cell[Entry]] = {}


class Running:
    def __init__(self) -> None:
        self.count: int = 0
        self.state: Cell[State] | None = None


class Turns:
    def __init__(self) -> None:
        self.told: list[Callable[[], None]] = []


RUNNING: Running = Running()
TURNS: Cell[Turns] = cell(Turns())


def next_number() -> int:
    global RUNNING
    RUNNING.count += 1
    return RUNNING.count


def has_context() -> bool:
    return RUNNING.state is not None


def running_context() -> Cell[State] | None:
    return RUNNING.state


def changed_context() -> Cell[State]:
    global RUNNING
    state = RUNNING.state
    if state is not None:
        return state
    made = cell(State(next_number()))
    made.at().is_entered = True
    RUNNING.state = made
    return made


def copied_context() -> Cell[State] | None:
    state = RUNNING.state
    if state is None:
        return None
    made = cell(State(next_number()))
    for key, entry in state.at().values.items():
        made.at().values[key] = entry
    return made


def switched(state: Cell[State] | None) -> Cell[State] | None:
    global RUNNING
    before = RUNNING.state
    RUNNING.state = state
    for told in TURNS.at().told:
        told()
    return before


def on_switch(told: own[Callable[[], None]]) -> None:
    TURNS.at().told.append(told)
