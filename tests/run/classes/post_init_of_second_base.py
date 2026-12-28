from dataclasses import dataclass


@dataclass
class Row:
    n: int


@dataclass
class Noted:
    def __post_init__(self) -> None:
        print("noted")


@dataclass
class Started:
    n: int

    def __post_init__(self) -> None:
        print("started", self.n)


class Entry(Row, Noted):
    pass


class Below(Entry):
    pass


@dataclass
class Again(Entry):
    m: int = 0


@dataclass
class Full(Row, Noted):
    pass


class Both(Started, Noted):
    pass


def main() -> None:
    print(Entry(1).n, Below(2).n)
    print(Again(3).n, Full(4).n, Both(5).n)


if __name__ == "__main__":
    main()
