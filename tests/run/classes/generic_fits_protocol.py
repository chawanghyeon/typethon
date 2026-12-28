from dataclasses import dataclass
from typing import Generic, Protocol, TypeVar

T = TypeVar("T")


class Labeled(Protocol):
    name: str

    def show(self) -> str: ...


@dataclass
class Flag:
    name: str

    def show(self) -> str:
        return "flag"


@dataclass
class Slot(Generic[T]):
    item: T
    name: str

    def show(self) -> str:
        return f"slot {self.item}"


@dataclass
class Deep(Slot[tuple[T, T]]):
    def show(self) -> str:
        return f"deep {self.item[0]}"


def build(n: int) -> list[Labeled]:
    out: list[Labeled] = [Flag("f"), Slot([1, 2], "list")]
    if n > 1:
        out.append(Slot("text", "str"))
        out.append(Deep((n, n + 1), "pair"))
    return out


def main() -> None:
    first: Labeled = Slot(2.5, "only")
    print(first.name, first.show())
    for x in build(5):
        print(x.name, x.show())


if __name__ == "__main__":
    main()
