from typing import Self

from typethon import inout

COUNT: int = 0


def bump() -> int:
    global COUNT
    COUNT += 10
    return COUNT


class Panel:
    def __init__(self) -> None:
        self.w: int = 0
        self.h: int = 0

    @property
    def width(self) -> int:
        return self.w

    @width.setter
    def width(self: inout[Self], value: int) -> None:
        self.w = max(value, 0)

    @property
    def height(self) -> int:
        return self.h

    @height.setter
    def height(self: inout[Self], value: int) -> None:
        self.h = max(value, 0)


def stepped(n: int) -> dict[str, int]:
    row: dict[str, int] = {}
    row["old"], row["new"] = n, (n := n + 1)
    row["last"] = n
    return row


def named() -> dict[str, str]:
    row: dict[str, str] = {}
    name = "ann"

    def longer() -> str:
        nonlocal name
        name = name + "!"
        return name

    row["first"], row["second"], row["third"] = name, longer(), name
    return row


def by_nested(panel: inout[Panel]) -> int:
    n = 1

    def step() -> int:
        nonlocal n
        n += 10
        return n

    panel.width, panel.height = n, step()
    return n


def by_walrus(panel: inout[Panel], n: int) -> int:
    panel.width, panel.height = n, (n := n + 1)
    return n


def sized(items: list[int]) -> dict[str, list[int]]:
    row: dict[str, list[int]] = {}
    kept = [*items, 1]
    row["items"], row["size"] = kept, [len(kept)]
    return row


def main() -> None:
    row = {"before": -1}
    row["before"], row["after"] = COUNT, bump()
    print(row)
    row["before"], row["after"], row["end"] = COUNT, bump(), COUNT
    print(row)
    print(stepped(4), named())
    panel = Panel()
    print(by_nested(panel), panel.width, panel.height)
    print(by_walrus(panel, 5), panel.width, panel.height)
    print(sized([2, 3]))


if __name__ == "__main__":
    main()
