from dataclasses import dataclass


@dataclass
class Span:
    start: int | None = None
    end: int | None = None

    @property
    def length(self):
        return self.end - self.start if self.start is not None and self.end is not None else None


def less(a: int | None, b: int | None):
    return a - b if a and b else None


def above(a: int, least: int):
    return a if a > least else None


def named(a: int, names: list[str]):
    return None if a >= len(names) else f"{a}:{names[a]}"


def early(a: int):
    if a > 5:
        return
    return a * 2 if a > 1 else None


def nothing(a: int):
    return print(a) if a else None


def main() -> None:
    print(Span(1, 4).length, Span(1).length, less(3, 1), less(3, None))
    print(above(3, 1), above(1, 3), named(0, ["x"]), named(1, ["x"]))
    print([early(i) for i in (1, 2, 9)])
    nothing(4)
    nothing(0)


if __name__ == "__main__":
    main()
