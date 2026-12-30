from enum import Enum


class Mode(str, Enum):
    FAST = "fast"

    def __str__(self) -> str:
        return f"<{self.value}>"


class Money:
    def __init__(self, cents: int) -> None:
        self.cents: int = cents

    def __format__(self, spec: str) -> str:
        return f"{self.cents / 100:.2f}{spec}"


def shown(value: float, spec: str) -> str:
    try:
        return format(value, spec)
    except ValueError as e:
        return str(e)


def main() -> None:
    name, n, ratio = "pear", 3, 2 / 3
    xs, d = [10, 20], {"k": 5}
    print("{} of {:>6}|".format(n, name))
    print("{0}-{1}-{0}".format(n, name), "{x}/{y!r}".format(x=n, y=name), "{0[1]} {1[k]}".format(xs, d))
    print("{:{}}|{:>{w}}".format(n, 5, name, w=7), "{{}} {k}".format_map(d))
    print("%d left, %s=%r %5.1f|%-4d|%04d|%x|%#o" % (n, name, name, ratio, n, n, 255, 8))
    print("%*d|%-*d|%.*f %c%c %%" % (5, n, 5, n, 2, ratio, 65, "b"), "%s" % xs, "%(k)05d" % d, "%d" % 2.9)
    print(f"{Mode.FAST:>8}|{Mode.FAST}", "{:>8}".format(Mode.FAST), f"{Money(250):kr} {Money(1)}")
    print(shown(-0.0, "z.0f"), shown(1234.5, "012,.1f"), shown(1.0, ".q"), shown(1.0, ",_"), shown(float("inf"), "09,"))
    print(ascii("é€"), f"{'ü'!a}", format(n, "+05d"), format(name))


if __name__ == "__main__":
    main()
