from __future__ import annotations

import asyncio
from dataclasses import dataclass

from typethon import inout


@dataclass
class Named:
    name: str


@dataclass
class Sized:
    size: int


@dataclass
class Flat:
    side: int


@dataclass
class State:
    user: Named | None


SHAPE: Named | Sized | Flat = Named("ann")
CURRENT: Named | None = None
STATE = State(None)
CALLS: list[str] = []


def turn(n: int) -> None:
    global SHAPE
    if n == 0:
        SHAPE = Named("bob")
    elif n == 1:
        SHAPE = Sized(7)
    else:
        SHAPE = Flat(3)


def logout() -> None:
    global CURRENT
    CURRENT = None


def login(name: str) -> None:
    global CURRENT
    CURRENT = Named(name)


def note(text: str) -> None:
    global CALLS
    CALLS.append(text)


def current() -> str:
    global CURRENT
    if CURRENT is None:
        CURRENT = Named("made")
    note("current")
    return CURRENT.name


def described(n: int) -> str:
    turn(n)
    if isinstance(SHAPE, Named):
        return SHAPE.name
    if isinstance(SHAPE, Sized):
        return f"size {SHAPE.size}"
    return f"side {SHAPE.side}"


def tested_again() -> None:
    if CURRENT is not None:
        print(CURRENT.name)
        logout()
        if CURRENT is not None:
            print("still", CURRENT.name)
    logout()
    print(CURRENT is not None and CURRENT.name == "made")
    login("eve")
    if CURRENT is None or CURRENT.name == "":
        return
    print(CURRENT.name)


def loops() -> None:
    names = ["x", "y"]
    while names:
        login(names.pop())
        if CURRENT is not None:
            print(CURRENT.name)
        logout()


def kept_by_other_calls() -> None:
    global STATE
    STATE.user = Named("kim")
    if STATE.user is not None:
        note(STATE.user.name)
        print(STATE.user.name, len(CALLS))


@dataclass
class Node:
    value: int
    next: Node | None


def bump(n: inout[Node]) -> int:
    n.value += 1
    return n.value


def target_kept() -> None:
    n = Node(1, Node(2, None))
    if n.next is not None:
        n.next.value = bump(n)
    print(n)


async def forget() -> None:
    global STATE
    STATE.user = None


async def waited() -> None:
    if STATE.user is not None:
        print(STATE.user.name)
        await forget()
        if STATE.user is None:
            print("forgotten")


async def main() -> None:
    print(current(), current())
    print([described(n) for n in range(3)])
    tested_again()
    loops()
    kept_by_other_calls()
    target_kept()
    await waited()


if __name__ == "__main__":
    asyncio.run(main())
