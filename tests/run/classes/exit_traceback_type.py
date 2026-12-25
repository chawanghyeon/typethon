from __future__ import annotations

from types import TracebackType
from typing import Self

from typethon import inout


class Step:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.open: bool = False

    def __enter__(self: inout[Self]) -> Self:
        self.open = True
        print("enter", self.name)
        return self

    def __exit__(
        self: inout[Self],
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.open = False
        print("exit", self.name)


def main() -> None:
    with Step("read"):
        print("reading")
    try:
        with Step("write"):
            raise ValueError("disk full")
    except ValueError as e:
        print("failed:", e)


if __name__ == "__main__":
    main()
