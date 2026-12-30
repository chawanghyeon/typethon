from enum import Enum
from typing import NamedTuple

SEEN: list[str] = []


class Bad(Enum):
    A = 1
    B = 2

    def __str__(self) -> str:
        global SEEN
        SEEN.append(self.name)
        if self is Bad.B:
            raise ValueError("no text for B")
        return self.name.lower()


class Pair(NamedTuple):
    a: str
    b: int

    def __str__(self) -> str:
        if self.b < 0:
            raise ValueError(f"negative {self.a}")
        return f"{self.a}/{self.b}"


class Dot(NamedTuple):
    x: int
    y: int

    def __str__(self) -> str:
        return f"({self.x};{self.y})"


def show(x: Bad | Pair | Dot | None) -> None:
    try:
        print("got", x, "end")
        print(f"[{x}]")
        print(str(x) + "!")
    except ValueError as e:
        print("error", e)


def main() -> None:
    xs: list[Bad | Pair | Dot | None] = [Bad.A, Bad.B, Pair("q", 3), Pair("z", -1), Dot(1, 2), None]
    for x in xs:
        show(x)
    print(SEEN)
    print(f"{Bad.A:<5}| {Bad.A!s:>4}| {Pair('a', 1)!s:^9}|")
    d = {"k": Dot(1, 2)}
    print(d["k"], d.get("k"), d.get("j"), d)
    print("%s and %5s" % (d["k"], Bad.A), f"{Dot(3, 4)} {Bad.A:>4}")  # noqa: UP031
    print(",".join(map(str, [Dot(1, 2), Dot(3, 4)])), ",".join(str(b) for b in Bad if b is Bad.A))
    t = (Bad.A, Dot(5, 6))
    print(t, t[1], t[0], *t)
    print(ValueError(f"{t[1]}"), str(d.get("k")).upper())


if __name__ == "__main__":
    main()
