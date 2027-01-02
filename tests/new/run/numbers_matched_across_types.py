from enum import IntEnum


class Level(IntEnum):
    LOW = 1
    HIGH = 2


def matched(value: int | float | bool) -> str:
    match value:
        case bool(flag):
            return f"flag {flag}"
        case 1:
            return "one"
        case int(n):
            return f"int {n}"
        case float(x):
            return f"float {x}"


def sized(value: float) -> str:
    match value:
        case 0:
            return "none"
        case 1.5:
            return "some"
        case -1:
            return "less"
        case _:
            return str(value)


def told(value: int | str | None) -> str:
    match value:
        case 1:
            return "one" + str(value + 1)
        case "a" | 2:
            return "a or 2"
        case None:
            return "none"
        case _:
            return f"other {value}"


def flagged(value: int | bool | str) -> str:
    match value:
        case 1:
            return "one"
        case True:
            return "yes"
        case 0 | "x":
            return "zero"
        case _:
            return f"other {value}"


def level(value: Level | int) -> str:
    match value:
        case 1:
            return "first"
        case Level.HIGH:
            return "second"
        case _:
            return "more"


def main() -> None:
    print(matched(True), matched(1), matched(1.0), matched(4), matched(4.5))
    print(sized(0.0), sized(1.5), sized(-1.0), sized(3.0))
    print(told(1), told("a"), told(2), told(None), told(3), told("b"))
    print(flagged(1), flagged(True), flagged(False), flagged("x"), flagged(5))
    print(level(1), level(Level.LOW), level(Level.HIGH), level(2), level(5))


if __name__ == "__main__":
    main()
