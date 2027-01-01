from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

Mode = Literal["idle", "busy", "done"]


@dataclass
class State:
    mode: Mode


STATE = State("idle")


def ends() -> Iterator[int]:
    global STATE
    yield 1
    STATE.mode = "done"
    yield 2


def only(mode: Literal["idle", "busy"]) -> None:
    print(mode)


def f() -> None:
    if STATE.mode != "done":
        for n in ends():
            only(STATE.mode)


def g() -> None:
    it = ends()
    if STATE.mode != "done":
        for n in it:
            only(STATE.mode)


def h() -> None:
    it = ends()
    if STATE.mode != "done":
        for n, k in zip(it, [1, 2]):
            only(STATE.mode)


def i() -> None:
    if STATE.mode != "done":
        for n in map(lambda x: x, ends()):
            only(STATE.mode)


def j() -> None:
    if STATE.mode != "done":
        for n in [x for x in ends()]:
            only(STATE.mode)


def k() -> None:
    if STATE.mode != "done":
        for n in enumerate(ends()):
            only(STATE.mode)


if __name__ == "__main__":
    f()
