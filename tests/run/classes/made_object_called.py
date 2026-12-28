from typethon import inout


class Scale:
    def __init__(self, by: int) -> None:
        self.by: int = by

    def __call__(self, n: int, extra: int = 0) -> int:
        return n * self.by + extra


class Counter:
    def __init__(self) -> None:
        self.n: int = 0

    def __call__(self: inout["Counter"]) -> int:
        self.n += 1
        return self.n


def scale_of(by: int) -> Scale:
    print("made", by)
    return Scale(by)


def main() -> None:
    print(Scale(3)(4), scale_of(2)(5, extra=1))
    scales = [Scale(1), Scale(10)]
    table = {"a": Scale(7)}
    print(scales[1](4), scales[-1](4, 2), table["a"](2))
    counters = [Counter()]
    counters[0]()
    print(counters[0](), counters[0].n, Counter()())


if __name__ == "__main__":
    main()
