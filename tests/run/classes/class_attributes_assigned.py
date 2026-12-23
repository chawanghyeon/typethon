from typing import ClassVar


class Counter:
    count: ClassVar[int] = 0
    label = "counter"

    def __init__(self, name: str) -> None:
        self.name: str = name
        Counter.count += 1

    @classmethod
    def make(cls, name: str) -> "Counter":
        cls.count += 10
        return cls(name)

    @classmethod
    def total(cls) -> int:
        return cls.count

    def describe(self) -> str:
        return f"{self.name}/{self.count}/{self.label}"


class Ledger:
    entries = 0

    def add(self, n: int) -> int:
        Ledger.entries += n
        return Ledger.entries


class Child(Ledger):
    def seen(self) -> int:
        return self.entries + Child.entries


def bump() -> None:
    Counter.count = Counter.count * 2
    Ledger.entries += 100


def main() -> None:
    a = Counter("a")
    b = Counter.make("b")
    print(a.describe(), b.describe(), Counter.total(), Counter.count)
    bump()
    print(Counter.count, Counter("c").describe(), Counter.total())
    ledger = Ledger()
    child = Child()
    print(ledger.add(2), child.add(3), child.seen(), Child.entries, Ledger.entries)
    bump()
    print(child.seen(), ledger.entries)


if __name__ == "__main__":
    main()
