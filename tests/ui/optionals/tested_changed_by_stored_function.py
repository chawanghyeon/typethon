from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from typethon import inout, own


@dataclass
class Node:
    name: str


@dataclass
class State:
    user: Node | None


def forget(slot: inout[Node | None]) -> None:
    slot = None
    print("forgot")


class Button:
    def __init__(self, act: own[Callable[[inout[Node | None]], None]]) -> None:
        self.act: Callable[[inout[Node | None]], None] = act


HOOKS: dict[str, Callable[[inout[Node | None]], None]] = {"out": forget}
STATE = State(Node("ann"))


def fire(name: str) -> None:
    global STATE
    HOOKS[name](STATE.user)


def press(button: Button) -> None:
    global STATE
    button.act(STATE.user)


def run(change: Callable[[inout[Node | None]], None]) -> None:
    global STATE
    change(STATE.user)


def from_table() -> None:
    if STATE.user is not None:
        fire("out")
        print(STATE.user.name)


def from_field() -> None:
    if STATE.user is not None:
        press(Button(forget))
        print(STATE.user.name)


def from_parameter() -> None:
    if STATE.user is not None:
        run(forget)
        print(STATE.user.name)


def main() -> None:
    from_table()
    from_field()
    from_parameter()


if __name__ == "__main__":
    main()
