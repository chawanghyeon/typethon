from typing import Self

from typethon import inout


class Base:
    def label(self) -> str:
        return "base"


class Counter(Base):
    count = 0

    def add(self: inout[Self]) -> None:
        self.count = self.count + 1


def main() -> None:
    c = Counter()
    c.add()
    print(c.count, c.label())


if __name__ == "__main__":
    main()
