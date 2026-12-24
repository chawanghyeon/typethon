from typing import Self

from typethon import inout, own


class Plain:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __add__(self, k: int) -> "Plain":
        print("add")
        return Plain(self.n + k)


class Both:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __add__(self, k: int) -> "Both":
        return Both(self.n + k)

    def __iadd__(self: inout[Self], k: int) -> Self:
        self.n += k * 100
        return self

    def __mul__(self, k: int) -> "Both":
        return Both(self.n * k)


class Rows:
    def __init__(self) -> None:
        self.rows: list[list[int]] = []

    def __iadd__(self: inout[Self], row: own[list[int]]) -> Self:
        self.rows.append(row)
        return self


def main() -> None:
    p = Plain(1)
    p += 2
    print(p.n)
    b = Both(1)
    other = b + 1
    b += 1
    print(other.n, b.n)
    b *= 2
    print(b.n)
    r = Rows()
    r += [1, 2]
    r += []
    r += [i * i for i in range(3)]
    print(r.rows)


if __name__ == "__main__":
    main()
