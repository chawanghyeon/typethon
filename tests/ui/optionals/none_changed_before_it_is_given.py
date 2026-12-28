from dataclasses import dataclass


@dataclass
class State:
    name: str | None
    value: bool | int | str


STATE = State(None, "a")


def fill() -> None:
    global STATE
    STATE.name = "filled"


def turn() -> None:
    global STATE
    STATE.value = True


def length() -> int | None:
    if STATE.name is None:
        fill()
        return STATE.name
    return len(STATE.name)


def length_again() -> int | None:
    if STATE.name is None:
        fill()
        if STATE.name is None:
            return STATE.name
    return 0


def kind() -> str:
    if isinstance(STATE.value, bool):
        return "bool"
    turn()
    if isinstance(STATE.value, int):
        return "int"
    return "str"


def main() -> None:
    print(length())
    print(length_again())
    print(kind())


if __name__ == "__main__":
    main()
