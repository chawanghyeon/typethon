from dataclasses import dataclass


@dataclass
class Page:
    size: int | None
    start: int | None = None

    def of(self, xs: list[str]) -> list[str]:
        return xs[self.start : self.size]


def even(n: int) -> int | None:
    print("even", n)
    return n if n % 2 == 0 else None


def main() -> None:
    xs = [1, 2, 3, 4, 5]
    text, data = "abcdef", b"abcdef"
    many: tuple[int, ...] = (1, 2, 3)
    sizes: list[int | None] = [None, 2, -1, 0, 99]
    for n in sizes:
        print(xs[:n], xs[n:], xs[n:n], xs[::2], xs[n::2], xs[:n:2], text[:n], text[n:], data[:n], many[n:])
    print(Page(2).of(["a", "b", "c"]), Page(None).of(["a", "b"]), Page(None, 1).of(["a", "b"]))
    print(xs[even(1) : even(4)], xs[None:2], xs[: 3 if len(xs) > 9 else None])
    rows: list[list[int]] = [[1], [2], [3]]
    for n in sizes[:2]:
        for row in rows[:n]:
            print(row)
        print(len(rows[n:]))

    for n in sizes[:3]:
        changed = [1, 2, 3, 4]
        changed[:n] = [0]
        print(changed)
        del changed[n:]
        print(changed)


if __name__ == "__main__":
    main()
