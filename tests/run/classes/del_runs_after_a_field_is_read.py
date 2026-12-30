from __future__ import annotations

from typethon import own


class Res:
    def __init__(self, name: str) -> None:
        self.names: list[str] = [name]
        self.label: str = name

    def __del__(self) -> None:
        print("del", self.names)


class Sub(Res):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.more: list[str] = [name * 2]


class Outer:
    def __init__(self, name: str) -> None:
        self.res: Res = Res(name)


def make(n: str) -> Res:
    return Res(n)


def label(r: own[Res]) -> str:
    return r.label


def main() -> None:
    a = Res("a").names
    print(a)
    b = make("b").names
    print(b)
    r = Res("c")
    c = r.names
    print(c)
    d = Outer("d").res
    print(d.names)
    print(label(Res("e")), Sub("f").more)
    g = Outer("g").res.names
    print(g)


if __name__ == "__main__":
    main()
