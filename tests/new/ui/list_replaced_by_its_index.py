from typing import Self

from typethon import inout


class Keys:
    def __init__(self) -> None:
        self.xs: list[int] = [1, 2, 3, 4]

    def replaced(self: inout[Self]) -> int:
        self.xs = [7, 8, 9, 10]
        return 0

    def shown(self: inout[Self]) -> int:
        return self.xs[self.replaced()]


def main() -> None:
    rows = {"a": [1], "b": [2]}
    for name, row in rows.items():
        rows[name].append(1)
        print(row)
    for name in rows:
        rows[name] = [3]
    print(Keys().shown())


if __name__ == "__main__":
    main()
