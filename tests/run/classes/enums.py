from dataclasses import dataclass
from enum import Enum, auto


class Color(Enum):
    RED = 1
    GREEN = 2
    BLUE = 4


class Status(Enum):
    ACTIVE = "active"
    BANNED = "banned"


class Step(Enum):
    FIRST = auto()
    SECOND = auto()
    THIRD = auto()


@dataclass
class Pixel:
    x: int
    color: Color


def warm(c: Color) -> bool:
    return c is Color.RED or c == Color.GREEN


def describe(s: Status | None) -> str:
    if s is None:
        return "unknown"
    return f"{s.name}={s.value}"


def main() -> None:
    c = Color.BLUE
    print(c, repr(c), c.name, c.value, f"{c}|{c!r}")
    print(Color.RED == Color.RED, Color.RED != Color.GREEN, c is Color.BLUE, c is not Color.RED)
    print(warm(Color.RED), warm(c), Color(2), Status("banned"), Step.THIRD.value)
    print([m.name for m in Color], list(Step))
    counts: dict[Color, int] = {Color.RED: 0, Color.BLUE: 0}
    counts[c] += 3
    print(counts, Color.RED in counts, Color.GREEN in counts)
    p = Pixel(3, Color.GREEN)
    q = Pixel(3, Color.GREEN)
    print(p, p == q, p.color.value)
    print(describe(Status.ACTIVE), describe(None), repr(Status.ACTIVE))
    pairs = [(Color.RED, Status.BANNED), (Color.BLUE, Status.ACTIVE)]
    print(pairs, sorted([s.value for s in Status]))
    seen = {Color.GREEN}
    seen.add(Color.RED)
    print(len(seen), Color.RED in seen, Color.BLUE in seen, f"[{c:>12}] [{Status.ACTIVE!s:<16}]")
    found: Color | None = None
    for m in Color:
        if m.value > 1 and found is None:
            found = m
    print(found, [Color.BLUE, Color.RED].index(Color.RED))
    try:
        print(counts[Color.GREEN])
    except KeyError as e:
        print("missing:", e)
    try:
        Color(3)
    except ValueError as e:
        print("error:", e)
    try:
        Status("gone")
    except ValueError as e:
        print("error:", e)


if __name__ == "__main__":
    main()
