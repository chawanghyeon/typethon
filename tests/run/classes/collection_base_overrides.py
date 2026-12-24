from abc import abstractmethod
from collections.abc import Iterator, Mapping, MutableMapping
from typing import Self

from typethon import borrow, inout, own


class Named(Mapping[str, int]):
    @abstractmethod
    def title(self) -> str: ...

    def describe(self) -> str:
        return f"{self.title()}: {len(self)}"


class Ages(Named):
    def __init__(self) -> None:
        self.data: dict[str, int] = {"ann": 30}

    def __getitem__(self, key: str) -> int:
        return self.data[key]

    def __iter__(self) -> Iterator[str]:
        yield from self.data

    def __len__(self) -> int:
        return len(self.data)

    def title(self) -> str:
        return "ages"


class Groups(MutableMapping[str, list[int]]):
    def __init__(self) -> None:
        self.data: dict[str, list[int]] = {}

    def __getitem__(self, key: str) -> borrow[list[int]]:
        return self.data[key]

    def __setitem__(self: inout[Self], key: str, value: own[list[int]]) -> None:
        self.data[key] = value

    def __delitem__(self: inout[Self], key: str) -> None:
        del self.data[key]

    def __iter__(self) -> Iterator[str]:
        yield from self.data

    def __len__(self) -> int:
        return len(self.data)

    def clear(self: inout[Self]) -> None:
        print("clearing", len(self.data))
        self.data.clear()


def main() -> None:
    ages = Ages()
    print(ages.describe(), ages.get("ann"), ages.get("bob"), "ann" in ages)
    print([(k, v) for k, v in ages.items()])
    groups = Groups()
    groups["a"] = [1, 2]
    groups["b"] = []
    found = groups.get("a")
    if found is not None:
        print(found, len(found))
    print(groups.get("c") is None, "b" in groups, [k for k in groups.keys()])
    del groups["b"]
    print(len(groups))
    groups.clear()
    print(len(groups))


if __name__ == "__main__":
    main()
