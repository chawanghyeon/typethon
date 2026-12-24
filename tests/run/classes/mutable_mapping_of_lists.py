from collections.abc import Iterator, MutableMapping
from typing import Self

from typethon import borrow, inout, own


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


def main() -> None:
    groups = Groups()
    groups["a"] = [1, 2]
    groups["b"] = []
    groups["c"] = [3]
    print(groups.pop("a"), groups.pop("zz", [9]), groups.pop("zz", None), groups.popitem(), len(groups))
    try:
        print(groups.pop("a"))
    except KeyError as e:
        print("missing", e)
    groups.setdefault("d", []).append(4)
    print(groups["d"])
    print(groups.setdefault("d", [7]))
    groups.clear()
    print(len(groups), groups.get("a"))


if __name__ == "__main__":
    main()
