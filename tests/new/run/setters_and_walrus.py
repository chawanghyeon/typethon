from __future__ import annotations

from enum import Enum
from typing import Self

from typethon import inout


class State(Enum):
    ON = "on"
    OFF = "off"


class Box:
    def __init__(self, width: int) -> None:
        self.w: int = 0
        self.width = width
        if width < 0:
            return
        self.w += 1

    @property
    def width(self) -> int:
        return self.w

    @width.setter
    def width(self: inout[Self], value: int) -> None:
        print("set", value)
        self.w = max(value, 0)


class Wide(Box):
    @property
    def width(self) -> int:
        return self.w * 2

    @width.setter
    def width(self: inout[Self], value: int) -> None:
        self.w = value // 2


class Vec:
    def __init__(self, x: int) -> None:
        self.x: int = x

    def __neg__(self) -> Vec:
        return Vec(-self.x)

    def __invert__(self) -> int:
        return ~self.x


def grown(box: inout[Box]) -> None:
    box.width += 10
    box.width = box.width + 1


def is_wide(box: Box) -> bool:
    return isinstance(box, Wide) and box.w > 1


def halved(n: int) -> int | None:
    return n // 2 if n % 2 == 0 else None


def shown(x: int | None) -> str:
    return "none" if x is None else f"int {x}"


def walked(n: int, on: bool) -> str:
    x: int | None = halved(6)
    assert x is not None
    print(shown(x := halved(n)) if on else "off")
    seen = [shown(x)]
    while (x := halved(n)) is not None and n < 9:
        n = x + 1
        seen.append(shown(x))
    seen.append(shown(x))
    if (x := halved(n)) is None:
        return f"{seen} missing {x}"
    return f"{seen} found {x + 1}"


def changed(old: State | None, new: State | None) -> bool:
    return old is not new


def main() -> None:
    box, wide = Box(3), Wide(8)
    grown(box)
    grown(wide)
    box.width -= 2
    print(box.width, box.w, wide.width, wide.w, Box(-4).w)
    print((-Vec(3)).x, ~Vec(3))
    print(walked(3, True), walked(8, False), walked(12, True))
    print(changed(State.ON, None), changed(State.ON, State.ON), changed(None, None))
    xs = [1, 5, 9]
    print(sum(x > 3 for x in xs), sum([x > 3 for x in xs]), is_wide(wide))


if __name__ == "__main__":
    main()
