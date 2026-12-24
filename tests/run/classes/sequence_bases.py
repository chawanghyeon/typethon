from collections.abc import MutableSequence, Sequence
from typing import Self

from typethon import inout


class Steps(Sequence[int]):
    def __init__(self, first: int, count: int) -> None:
        self.first: int = first
        self.size: int = count

    def __getitem__(self, index: int) -> int:  # type: ignore
        at = index + self.size if index < 0 else index
        if at < 0 or at >= self.size:
            raise IndexError("no such step")
        return self.first + at % 3

    def __len__(self) -> int:
        return self.size


class Names(MutableSequence[str]):
    def __init__(self) -> None:
        self.held: list[str] = []

    def __getitem__(self, index: int) -> str:  # type: ignore
        return self.held[index]

    def __setitem__(self: inout[Self], index: int, value: str) -> None:  # type: ignore
        self.held[index] = value

    def __delitem__(self: inout[Self], index: int) -> None:  # type: ignore
        del self.held[index]

    def __len__(self) -> int:
        return len(self.held)

    def insert(self: inout[Self], index: int, value: str) -> None:
        self.held.insert(index, value.strip())


def main() -> None:
    steps = Steps(5, 7)
    print([s for s in steps], steps[-1], 7 in steps, 9 in steps)
    print(steps.count(5), steps.index(5), steps.index(5, 1), steps.index(5, -3), steps.index(6, 0, 2))
    try:
        print(steps.index(5, 1, 3))
    except ValueError as e:
        print("not found", len(str(e)))
    try:
        print(steps[7])
    except IndexError as e:
        print(e)
    names = Names()
    names.append(" ann ")
    names.extend(["bob", "cy "])
    print(names.held, len(names))
    names.reverse()
    print(names.held)
    names[0] = "dan"
    names.remove("bob")
    print(names.held, "bob" in names)
    try:
        names.remove("zed")
    except ValueError:
        print("no zed")
    more = Names()
    more.extend(names)
    more.append("eve")
    print(more.pop(0), more.pop(), more.held)
    more.clear()
    print(len(more))
    try:
        more.pop()
    except IndexError:
        print("empty")


if __name__ == "__main__":
    main()
