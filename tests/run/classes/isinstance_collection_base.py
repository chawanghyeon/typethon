from collections.abc import Iterator, Mapping, MutableMapping, MutableSequence, Sequence, Set
from typing import Self

from typethon import inout


class Settings(MutableMapping[str, int]):
    def __init__(self) -> None:
        self.held: dict[str, int] = {}

    def __getitem__(self, key: str) -> int:
        return self.held[key]

    def __setitem__(self: inout[Self], key: str, value: int) -> None:
        self.held[key] = value

    def __delitem__(self: inout[Self], key: str) -> None:
        del self.held[key]

    def __iter__(self) -> Iterator[str]:
        yield from self.held

    def __len__(self) -> int:
        return len(self.held)


class Node:
    def __init__(self, name: str) -> None:
        self.name: str = name


def changing(value: int | dict[str, int] | Settings) -> str:
    if isinstance(value, MutableMapping):
        return "table"
    return f"number {value}"


def reading(value: int | dict[str, int] | Settings | Node) -> str:
    if isinstance(value, Mapping):
        return "table"
    if isinstance(value, Node):
        return value.name
    return "number"


def items(value: list[int] | set[int] | str) -> str:
    if isinstance(value, MutableSequence):
        return f"list {value[0]}"
    if isinstance(value, Set):
        return f"set {sorted(value)}"
    return value


def several(value: Node | list[int]) -> int:
    return len(value) if isinstance(value, Sequence) else 0


def main() -> None:
    settings = Settings()
    settings["depth"] = 4
    print(changing(settings), changing({"a": 1}), changing(7))
    print(reading(settings), reading({"a": 1}), reading(7), reading(Node("leaf")))
    print(items([3]), items({2, 1}), items("text"))
    print(several(Node("leaf")), several([1, 2]))


if __name__ == "__main__":
    main()
