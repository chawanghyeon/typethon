from __future__ import annotations

import sys
from collections.abc import Callable

from typethon import own


class Handler:
    def __init__(self, name: str, answer: own[Callable[[], None]]) -> None:
        self.name: str = name
        self.answer: Callable[[], None] = answer


HANDLERS: list[Handler] = []


def register(name: str, answer: own[Callable[[], None]]) -> None:
    HANDLERS.append(Handler(name, answer))


def unregister(name: str) -> None:
    for i in range(len(HANDLERS) - 1, -1, -1):
        if HANDLERS[i].name == name:
            HANDLERS.pop(i)


def run_handlers() -> None:
    while HANDLERS:
        handler = HANDLERS.pop()
        try:
            handler.answer()
        except (Exception, SystemExit) as error:
            shown = f"{type(error).__name__}: {error}"
            print(f"Exception ignored in atexit callback {handler.name}\n{shown}", file=sys.stderr)


__all__ = [
    "register",
    "unregister",
]
