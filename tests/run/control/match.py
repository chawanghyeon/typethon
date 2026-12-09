from enum import Enum, auto


class Color(Enum):
    RED = auto()
    GREEN = auto()
    BLUE = auto()


def color_name(c: Color) -> str:
    match c:
        case Color.RED:
            return "red"
        case Color.GREEN | Color.BLUE:
            return "cool"


def describe(n: int) -> str:
    match n:
        case 0:
            return "zero"
        case 1 | 2 | 3:
            return "small"
        case -1:
            return "minus one"
        case big if big > 100:
            return f"big {big}"
        case other:
            return f"other {other}"


def command(text: str) -> int:
    match text:
        case "go":
            return 1
        case "stop":
            return 2
        case _:
            return 0


def flag(b: bool) -> str:
    match b:
        case True:
            return "on"
        case False:
            return "off"


def maybe(x: int | None) -> int:
    match x:
        case None:
            return -1
        case 7:
            return 70
        case v:
            return v + 1


def point(p: tuple[int, int]) -> str:
    match p:
        case (0, 0):
            return "origin"
        case (0, y):
            return f"y axis {y}"
        case (x, 0) if x > 0:
            return f"positive x axis {x}"
        case (x, y) as whole:
            return f"{whole} {x + y}"


def pair(t: tuple[str, int | None]) -> str:
    match t:
        case ("a", None):
            return "a without"
        case (name, None):
            return f"{name} without"
        case (name, n):
            return f"{name} {n}"


def total(entry: tuple[str, list[int]]) -> str:
    match entry:
        case ("skip", _):
            return "skipped"
        case (name, values):
            return f"{name} {sum(values)}"


def make(n: int) -> tuple[str, int]:
    return ("item", n)


def fallthrough(n: int) -> list[str]:
    seen: list[str] = []
    match n % 4:
        case 0:
            seen.append("zero")
        case 1:
            seen.append("one")
        case _:
            pass
    seen.append("end")
    return seen


def is_even(n: int) -> bool:
    return n % 2 == 0


def parity(n: int) -> str:
    match n:
        case 0:
            return "zero"
        case k if is_even(k):
            return f"even {k}"
        case k:
            return f"odd {k}"


def nested(c: Color | None, n: int) -> str:
    match c:
        case None:
            return "nothing"
        case Color.RED:
            match n:
                case 1:
                    return "one red"
                case _:
                    return "red"
        case other:
            return color_name(other)


def loops() -> None:
    for x in [1, 2]:
        match x:
            case 1:
                print("first loop one")
            case _:
                print("first loop", x)
    for x in [3]:
        match x:
            case 3:
                print("second loop three")
            case _:
                print("second loop", x)


def main() -> None:
    for c in Color:
        print(color_name(c))
    for n in [0, 2, -1, 500, 50]:
        print(describe(n))
    print(command("go"), command("stop"), command("wait"))
    print(flag(True), flag(False))
    print(maybe(None), maybe(7), maybe(3))
    for p in [(0, 0), (0, 5), (4, 0), (-4, 0), (2, 3)]:
        print(point(p))
    print(pair(("a", None)), pair(("b", None)), pair(("c", 3)))
    match make(5):
        case (label, count) if count > 3:
            print(label, count)
        case (label, _):
            print(label)
    print(total(("skip", [1])), total(("sum", [1, 2, 3])))
    print(fallthrough(4), fallthrough(5), fallthrough(6))
    print(parity(0), parity(4), parity(5))
    print(nested(None, 1), nested(Color.RED, 1), nested(Color.RED, 2), nested(Color.BLUE, 1))
    loops()
    words = ["x", "y"]
    match len(words):
        case 2:
            print("two words")
        case _:
            print("other")


if __name__ == "__main__":
    main()
