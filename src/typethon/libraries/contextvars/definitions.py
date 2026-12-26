from __future__ import annotations

from collections.abc import Callable
from typing import Generic, TypeVar

from typethon import own

T = TypeVar("T")


class Token(Generic[T]):
    def __init__(self, *, ttw__state: own[ttw__context_token]) -> None:
        self.ttw__state: ttw__context_token = ttw__state


class ContextVar(Generic[T]):
    def __init__(self, name: str, *, ttw__default: own[list[T]]) -> None:
        self.name: str = name
        self.ttw__number: int = ttw__native_context_number()
        self.ttw__default: list[T] = ttw__default

    def get(self, default: own[T | None] = None) -> T | None:
        if ttw__native_context_has(self.ttw__number):
            return ttw__native_context_value(self.ttw__number, self.ttw__default)
        return default

    def ttw__get_or(self, default: own[T]) -> T:
        if ttw__native_context_has(self.ttw__number):
            return ttw__native_context_value(self.ttw__number, self.ttw__default)
        return default

    def ttw__get_value(self) -> T:
        if len(self.ttw__default) == 0 and not ttw__native_context_has(self.ttw__number):
            raise LookupError(f"<ContextVar name={self.name!r}>")
        return ttw__native_context_value(self.ttw__number, self.ttw__default)

    def set(self, value: own[T]) -> Token[T]:
        return Token[T](ttw__state=ttw__native_context_set(self.ttw__number, value))

    def reset(self, token: Token[T]) -> None:
        problem = ttw__native_context_reset(self.ttw__number, token.ttw__state)
        if problem == 1:
            raise RuntimeError("<Token used> has already been used once")
        if problem == 2:
            raise ValueError("<Token> was created by a different ContextVar")
        if problem == 3:
            raise ValueError("<Token> was created in a different Context")


class Context:
    def __init__(self, *, ttw__state: own[ttw__context]) -> None:
        self.ttw__state: ttw__context = ttw__state

    def run(self, function: Callable[[], None]) -> None:
        if ttw__native_context_entered(self.ttw__state):
            raise RuntimeError("cannot enter context: <Context> is already entered")
        outer = ttw__native_context_enter(self.ttw__state)
        try:
            function()
        finally:
            ttw__native_context_leave(self.ttw__state, outer)

    def copy(self) -> Context:
        return Context(ttw__state=ttw__native_context_duplicate(self.ttw__state))


def Context__empty() -> Context:
    return Context(ttw__state=ttw__native_context_empty())


def copy_context() -> Context:
    return Context(ttw__state=ttw__native_context_current())


__all__ = ["Context", "ContextVar", "Token", "copy_context"]
