from typethon import own
from typing import Any


class State:
    def __init__(self) -> None:
        self.value: Any = 1


STATE = State()


def reset(value: own[Any]) -> None:
    global STATE
    STATE.value = value


def after_a_read() -> None:
    if isinstance(STATE.value, int):
        print(STATE.value * 2)
        reset("5")
        print(STATE.value * 2)


def before_a_read() -> None:
    if isinstance(STATE.value, int):
        reset(2.0)
        print(STATE.value * 3)


def tested_again() -> None:
    if isinstance(STATE.value, int):
        reset(4)
        if isinstance(STATE.value, int):
            print(STATE.value * 3)


def main() -> None:
    after_a_read()
    before_a_read()
    tested_again()


if __name__ == "__main__":
    main()
