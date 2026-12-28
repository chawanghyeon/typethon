from dataclasses import dataclass
from typing import Literal

Mode = Literal["idle", "busy", "done"]


@dataclass
class State:
    mode: Mode
    steps: int = 0


STATE = State("idle")
FIXED = State("busy")
MAYBE: Mode | None = None


def step() -> None:
    global STATE
    STATE.steps += 1
    if STATE.steps > 1:
        STATE.mode = "done"


def fill() -> None:
    global MAYBE
    MAYBE = "busy"


def working(mode: Literal["idle", "busy"]) -> str:
    return f"working {mode}"


def of_module() -> None:
    if STATE.mode != "done":
        print("steps", STATE.steps, len(STATE.mode))
        print(working(STATE.mode))
        step()
        if STATE.mode != "done":
            print(working(STATE.mode))


def of_constant() -> None:
    if FIXED.mode != "done":
        step()
        print(working(FIXED.mode))


def of_parameter(state: State) -> None:
    if state.mode != "done":
        step()
        print(working(state.mode))


def of_local() -> None:
    mode = STATE.mode
    if mode != "done":
        step()
        print(working(mode))


def of_optional() -> None:
    fill()
    if MAYBE is not None:
        print("maybe", MAYBE)
        kept: Mode = MAYBE
        print(kept)


def of_picked_optional() -> None:
    fill()
    if MAYBE is not None:
        if MAYBE == "busy":
            step()
        print(MAYBE.upper())


def in_loop(names: list[str]) -> None:
    found: list[str] = []
    if STATE.mode != "done":
        for name in names:
            found.append(name.strip())
            match STATE.mode:
                case "idle":
                    print("idle", name)
                case "busy":
                    print("busy", name)
    print(found)


def main() -> None:
    in_loop(["a ", "b"])
    of_local()
    of_module()
    of_module()
    of_constant()
    of_parameter(State("idle"))
    of_optional()
    of_picked_optional()


if __name__ == "__main__":
    main()
