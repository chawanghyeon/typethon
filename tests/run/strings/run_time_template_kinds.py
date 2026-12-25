from typing import Any


class P:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __str__(self) -> str:
        return f"P{self.n}"

    def __repr__(self) -> str:
        return f"P({self.n})"


def log(fmt: str, *args: Any) -> str:
    return fmt % args


def say(fmt: str, *args: str | int) -> str:
    return fmt % args


def kinds(fmt: str, v: int | str | P | None) -> str:
    try:
        return fmt % v + "|" + fmt % (v,)
    except (TypeError, ValueError) as e:
        return str(e)


def new(fmt: str, v: Any, w: float | bool) -> str:
    try:
        return fmt.format(v, w)
    except (TypeError, ValueError) as e:
        return str(e)


def main() -> None:
    print(log("%s %d %r %5.1f %a", "a", 3, "b", 2.25, None), say("%s-%s", 1, "x"))
    values: list[Any] = [1, True, 2.5, "héy", None, [1, "a"], {"k": None}]
    for fmt in ["%s", "%r", "%a", "%d", "%x", "%.2f", "%c", "%5s"]:
        for v in values:
            try:
                print(fmt, log(fmt, v))
            except (TypeError, ValueError, OverflowError) as e:
                print(fmt, e)
        print(fmt, kinds(fmt, 3), kinds(fmt, "x"), kinds(fmt, P(1)), kinds(fmt, None))
    for fmt in ["{} {}", "{!r:>9}{:6}", "{:>4}{:d}", "{0:05}{1}"]:
        for v in values:
            print(fmt, new(fmt, v, True), new(fmt, v, 1.5))


if __name__ == "__main__":
    main()
