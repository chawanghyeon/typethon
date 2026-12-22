from __future__ import annotations

from dataclasses import dataclass, field

COUNT = 3


def fresh() -> list[int]:
    print("made")
    return [COUNT]


@dataclass
class Base:
    ident: int
    items: list[int] = field(default_factory=fresh)

    def __post_init__(self) -> None:
        if self.ident < 0:
            raise ValueError(f"bad {self.ident}")
        self.items.append(self.ident)


@dataclass
class Child(Base):
    name: str = "c"
    links: dict[str, list[Base]] = field(default_factory=lambda: {"a": [Base(7)]}, kw_only=True)

    def __post_init__(self) -> None:
        super().__post_init__()
        self.name = self.name.upper()


@dataclass(frozen=True)
class Key:
    a: int
    b: str = field(default="z")

    def shifted(self, by: int) -> Key:
        return Key(self.a + by, self.b)


def main() -> None:
    print(Base(1), Base(2, [9]))
    for n in [3, -1]:
        try:
            print(Child(n, name="x"))
        except ValueError as e:
            print("error", e)
    c = Child(4, links={})
    c.links["k"] = [Base(5)]
    print(c, c == Child(4, links={}))
    keys = [Key(1), Key(2, "b")]
    print(keys, keys[0] == Key(1), keys[1].shifted(3))


if __name__ == "__main__":
    main()
