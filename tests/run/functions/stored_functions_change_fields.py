from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from typethon import inout


@dataclass
class Node:
    name: str


@dataclass
class State:
    user: Node | None
    seen: list[str]


def forget(slot: inout[Node | None]) -> None:
    slot = None


def rename(slot: inout[Node | None]) -> None:
    if slot is not None:
        slot.name += "!"


def note(seen: inout[list[str]]) -> None:
    seen.append(f"note {len(seen)}")


HOOKS: dict[str, Callable[[inout[Node | None]], None]] = {"out": forget, "rename": rename}
NOTES: list[Callable[[inout[list[str]]], None]] = [note]
STATE = State(Node("ann"), [])


def fire(name: str) -> None:
    global STATE
    HOOKS[name](STATE.user)


def noted() -> None:
    global STATE
    for step in NOTES:
        step(STATE.seen)


def shown() -> str:
    return "nobody" if STATE.user is None else STATE.user.name


def main() -> None:
    if STATE.user is not None:
        noted()
        print(STATE.user.name, STATE.seen)
    for name in ["rename", "out", "rename"]:
        fire(name)
        print(name, shown())
    if STATE.user is None:
        noted()
    print(STATE)


if __name__ == "__main__":
    main()
