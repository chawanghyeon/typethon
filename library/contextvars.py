from collections.abc import Callable
from typing import Self

from _contexts import (
    Entry,
    EntryOf,
    State,
    changed_context,
    copied_context,
    next_number,
    running_context,
    switched,
)
from typethon import own

__all__ = ["Context", "ContextVar", "Token", "copy_context"]


@handle
class Token[T]:
    def __init__(self, number: int, name: str, place: int, before: Cell[Entry] | None) -> None:
        self.__number: int = number
        self.__name: str = name
        self.__place: int = place
        self.__before: Cell[Entry] | None = before
        self.__is_used: Cell[bool] = cell(False)

    @inner
    def undo(self, number: int) -> None:
        if self.__is_used.at():
            raise RuntimeError(f"{self!r} has already been used once")
        if self.__number != number:
            raise ValueError(f"{self!r} was created by a different ContextVar")
        state = changed_context()
        if state.at().number != self.__place:
            raise ValueError(f"{self!r} was created in a different Context")
        spot = self.__is_used.spot
        raw_put(spot, 0, True)
        before = self.__before
        if before is None:
            del state.at().values[number]
        else:
            state.at().values[number] = before

    def __repr__(self) -> str:
        used = " used" if self.__is_used.at() else ""
        return f"<Token{used} var=<ContextVar name={self.__name!r}>>"


@handle
class ContextVar[T]:
    def __init__(self, name: str) -> None:
        self.__name: str = name
        self.__number: int = next_number()
        self.__default: Cell[Entry] | None = None

    @property
    def name(self) -> str:
        return self.__name

    @inner
    def start(self, default: own[T]) -> ContextVar[T]:
        made: ContextVar[T] = ContextVar(self.__name)
        made.__default = entry_of(default)
        return made

    @inner
    def number(self) -> int:
        return self.__number

    @inner
    def found(self) -> Cell[Entry] | None:
        state = running_context()
        if state is not None:
            entry = state.at().values.get(self.__number)
            if entry is not None:
                return entry
        return None

    def get(self) -> T:
        entry = self.found() or self.__default
        if entry is None:
            raise LookupError(repr(self))
        return value_in(entry)

    def get__1[D](self, default: own[D]) -> T | D:
        entry = self.found()
        if entry is None:
            return default
        value: T = value_in(entry)
        return value

    def set(self, value: own[T]) -> Token[T]:
        state = changed_context()
        before = state.at().values.get(self.__number)
        state.at().values[self.__number] = entry_of(value)
        return Token(self.__number, self.__name, state.at().number, before)

    def reset(self, token: Token[T]) -> None:
        token.undo(self.__number)

    def __repr__(self) -> str:
        return f"<ContextVar name={self.__name!r}>"


def ContextVar__default[T](name: str, *, default: own[T]) -> ContextVar[T]:  # noqa: N802
    made: ContextVar[T] = ContextVar(name)
    return made.start(default)


def entry_of[T](value: own[T]) -> Cell[Entry]:
    held = EntryOf(value)
    if not raw_shares(held.spot):
        raw_lacks(
            "a context gives its value to each task, so it keeps values that never change",
            "keep a text, a number or a tuple of them, or a frozen dataclass",
        )
    made: Entry = held
    return cell(made)


def value_in[T](entry: Cell[Entry]) -> T:
    held = entry.at()
    if isinstance(held, EntryOf[T]):
        return raw_copy(raw_at(held.spot, 0))
    raise LookupError


@handle
class Context:
    def __init__(self) -> None:
        self.__state: Cell[State] = cell(State(next_number()))

    @inner
    def over(self, state: Cell[State]) -> Context:
        made = Context()
        made.__state = state
        return made

    def run[R](self, callable: Callable[[], R]) -> R:
        state = self.__state
        if state.at().is_entered:
            raise RuntimeError(f"cannot enter context: {self!r} is already entered")
        state.at().is_entered = True
        before = switched(state)
        try:
            return callable()
        finally:
            switched(before)
            state.at().is_entered = False

    def copy(self) -> Context:
        made = cell(State(next_number()))
        for key, entry in self.__state.at().values.items():
            made.at().values[key] = entry
        return Context().over(made)

    def __len__(self) -> int:
        return len(self.__state.at().values)

    def __contains__[T](self, var: ContextVar[T]) -> bool:
        return var.number() in self.__state.at().values

    def __repr__(self) -> str:
        return f"<Context object at {self.__state.at().number:#x}>"


def copy_context() -> Context:
    made = copied_context()
    return Context() if made is None else Context().over(made)
