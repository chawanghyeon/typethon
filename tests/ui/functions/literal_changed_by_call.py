from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal


@dataclass
class State:
    mode: Literal["idle", "busy", "done"]
    steps: int = 0


STATE = State("idle")
LEVEL: Literal[1, 2, 3] = 3
HANDLERS: list[Callable[[int], str]] = []


def step(last: int) -> bool:
    global STATE
    STATE.steps += 1
    if STATE.steps > last:
        STATE.mode = "done"
    return STATE.mode != "done"


def lower() -> None:
    global LEVEL
    LEVEL = 1 if LEVEL == 2 else 2


def after_call() -> None:
    if STATE.mode != "done":
        step(9)
        match STATE.mode:
            case "idle":
                print("is idle")
            case "busy":
                print("is busy")


def after_test() -> None:
    if STATE.mode != "done" and step(9):
        match STATE.mode:
            case "idle":
                print("is idle")
            case "busy":
                print("is busy")


def in_handler() -> None:
    if LEVEL != 1:
        try:
            lower()
            raise ValueError("again")
        except ValueError as e:
            match LEVEL:
                case 3:
                    print("three", e)
                case 2:
                    print("two", e)


def make() -> Callable[[int], str]:
    mode: Literal["new", "used"] = "new"

    def run(depth: int) -> str:
        nonlocal mode
        if mode == "used":
            return "again"
        if depth > 0:
            print(HANDLERS[0](depth - 1))
        match mode:
            case "new":
                mode = "used"
        return "first"

    return run


def main() -> None:
    global HANDLERS
    HANDLERS.append(make())
    after_call()
    after_test()
    in_handler()
    print(HANDLERS[0](0), HANDLERS[0](1))


if __name__ == "__main__":
    main()
