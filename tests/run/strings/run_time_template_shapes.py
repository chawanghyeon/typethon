import sys
from datetime import date
from enum import Enum, IntEnum


class Color(Enum):
    RED = "r"


class Level(IntEnum):
    LOW = 1


class Money:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __format__(self, spec: str) -> str:
        return f"<{self.n}{spec}>"

    def __str__(self) -> str:
        return "money"

    def __repr__(self) -> str:
        return "Money"


MESSAGES = {"hi": "hello {name}, {n:>4}", "bye": "bye %(name)s %(n)05d"}
ROW = "%-10s|%6.2f|%s"


def translate(key: str, **values: int) -> str:
    return MESSAGES[key].format(**values)


def main() -> None:
    print(MESSAGES["hi"].format(name="ann", n=3))
    print(MESSAGES["bye"] % {"name": "ann", "n": 3})
    print(translate("hi", name=1, n=2))
    print(ROW % ("a", 1.5, date(2024, 1, 2)))
    fmt = " ".join(["{}"] * 6)
    print(fmt.format(Color.RED, Level.LOW, Money(3), [1.5], None, b"x"))
    print("{0} {0!r} {1:*^9}".strip().format(Money(2), "ab"))
    print("%s %r %d".strip() % (Money(2), Color.RED, Level.LOW))
    widths = [3, 5]
    line = "  ".join("{:<%d}" % w for w in widths)  # noqa: UP031
    print(line.format("a", "b") + "|")
    header = "".join(["%%-%ds" % w for w in widths])  # noqa: UP031
    print(header % ("x", "y") + "|", file=sys.stdout)
    for bad in ["{", "}", "{:d}", "{1}", "{a}", "{0!z}", "{}{0}", "{:10", "%d", "%", "%z", "%(a)s", "%s %s", "none"]:
        try:
            print(bad.format("x"))
        except (ValueError, KeyError, IndexError) as e:
            print(type(e).__name__, e)
        try:
            print(bad % "x")
        except (ValueError, TypeError, KeyError) as e:
            print(type(e).__name__, e)


if __name__ == "__main__":
    main()
