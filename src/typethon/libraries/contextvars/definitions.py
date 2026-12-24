from __future__ import annotations

from collections.abc import Callable
from typing import Generic, TypeVar

from typethon import own

T = TypeVar("T")


class Token(Generic[T]):
    def __init__(self, state: own[ttw__context_token]) -> None:
        self.state: ttw__context_token = state


class ContextVar(Generic[T]):
    def __init__(self, name: str, default: own[list[T]]) -> None:
        self.name: str = name
        self.number: int = ttw__native_context_number()
        self.default: list[T] = default

    def get(self, default: own[T | None] = None) -> T | None:
        if ttw__native_context_has(self.number):
            return ttw__native_context_value(self.number, self.default)
        return default

    def get_or(self, default: own[T]) -> T:
        if ttw__native_context_has(self.number):
            return ttw__native_context_value(self.number, self.default)
        return default

    def get_value(self) -> T:
        if len(self.default) == 0 and not ttw__native_context_has(self.number):
            raise LookupError(f"<ContextVar name={self.name!r}>")
        return ttw__native_context_value(self.number, self.default)

    def set(self, value: own[T]) -> Token[T]:
        return Token[T](ttw__native_context_set(self.number, value))

    def reset(self, token: Token[T]) -> None:
        problem = ttw__native_context_reset(self.number, token.state)
        if problem == 1:
            raise RuntimeError("<Token used> has already been used once")
        if problem == 2:
            raise ValueError("<Token> was created by a different ContextVar")
        if problem == 3:
            raise ValueError("<Token> was created in a different Context")


class Context:
    def __init__(self, state: own[ttw__context]) -> None:
        self.state: ttw__context = state

    def run(self, function: Callable[[], None]) -> None:
        if ttw__native_context_entered(self.state):
            raise RuntimeError("cannot enter context: <Context> is already entered")
        outer = ttw__native_context_enter(self.state)
        try:
            function()
        finally:
            ttw__native_context_leave(self.state, outer)

    def copy(self) -> Context:
        return Context(ttw__native_context_duplicate(self.state))


def Context__empty() -> Context:
    return Context(ttw__native_context_empty())


def copy_context() -> Context:
    return Context(ttw__native_context_current())


__all__ = ["Context", "ContextVar", "Token", "copy_context"]
