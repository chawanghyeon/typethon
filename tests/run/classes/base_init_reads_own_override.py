from typing import Self

from typethon import inout


class Base:
    SIZE = 4

    def __init__(self) -> None:
        self.size: int = self.SIZE
        self.name: str = type(self).__name__
        self.log: list[str] = []
        self.note()

    def note(self: inout[Self]) -> None:
        self.log.append(self.told())

    def told(self) -> str:
        return f"base {self.size}"

    def shown(self) -> str:
        return "shown by Base"


class Mid(Base):
    SIZE = 8

    def told(self) -> str:
        return f"mid {self.size}"


class Row:
    LIMIT = 2

    def __init__(self) -> None:
        self.limit: int = self.LIMIT
        self.log: list[str] = []
        self.log.append(self.told())

    def told(self) -> str:
        return f"row {self.limit}"

    def shown(self) -> str:
        return "shown by Row"


class Wide(Row):
    LIMIT = 9

    def told(self) -> str:
        return f"wide {self.limit}"


class Named(Wide):
    def __init__(self, name: str) -> None:
        super().__init__()
        self.name: str = name

    def shown(self) -> str:
        return f"shown by {self.name}"


def main() -> None:
    a, b = Base(), Mid()
    print(a.size, a.name, a.log, a.shown())
    print(b.size, b.name, b.log, b.shown())
    c, d = Wide(), Named("n")
    print(c.limit, c.log, c.shown())
    print(d.limit, d.log, d.name, d.shown())


if __name__ == "__main__":
    main()
