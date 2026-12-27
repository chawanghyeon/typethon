from dataclasses import dataclass, field


@dataclass(order=True)
class Lone:
    major: int
    note: str = field(compare=False)
    minor: int = 0


@dataclass(order=True)
class Key:
    major: int
    note: str = field(compare=False)
    minor: int = 0


@dataclass
class Named(Key):
    name: str = ""


class Bare(Key):
    pass


class Far(Bare):
    def __init__(self, major: int) -> None:
        super().__init__(major, "far", 1)


class Turned(Key):
    def __lt__(self, other: Key) -> bool:
        return self.minor < other.minor


@dataclass(order=True)
class Longer(Named):
    major: int
    size: int = 0


@dataclass(order=True, kw_only=True)
class Only:
    n: int
    note: str = field(compare=False, repr=False, default="")


def main() -> None:
    a, b = Lone(1, "z", 1), Lone(1, "a", 1)
    print(a < b, a <= b, a > b, a >= b, a == b)
    keys = [Lone(2, "a", 5), Lone(1, "y", 1), Lone(1, "x", 2), Lone(1, "w", 1)]
    keys.sort()
    print([k.note for k in keys])
    print(Named(1, "", 2, "z") < Named(1, "", 2, "a"), Named(1, "", 2, "z") <= Named(1, "", 2, "a"))
    print(Bare(1, "", 1) < Bare(1, "", 2), Bare(1, "", 1) >= Bare(1, "", 2), Far(1) < Far(2), Far(2) <= Far(1))
    e, f = Turned(1, "", 9), Turned(2, "", 1)
    print(e < f, e > f, e <= f, e >= f)
    print(Longer(1, "", 2, "a", 5) < Longer(1, "", 2, "b", 1), Longer(1, "", 2, "a", 5) > Longer(1, "", 2, "a", 1))
    print(Only(n=1, note="b") < Only(n=1, note="a"), Only(n=1, note="b") == Only(n=1), Only(n=2, note="c"))


if __name__ == "__main__":
    main()
