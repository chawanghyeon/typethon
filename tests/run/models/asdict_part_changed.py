from dataclasses import asdict, dataclass
from enum import Enum
from typing import NamedTuple


class Row(NamedTuple):
    a: int
    b: int
    c: int
    d: int
    e: int
    f: int
    tags: list[int]


class Mode(str, Enum):  # noqa: UP042
    LONG = "abcdefghij"


@dataclass
class Box:
    row: Row
    mode: Mode


def main() -> None:
    kept = asdict(Box(Row(1, 2, 3, 4, 5, 6, [7]), Mode.LONG))
    for at in (6, 0, -1):
        try:
            kept["row"][at].append(8)
        except TypeError as e:
            print(e)
    try:
        kept["mode"][6]["x"] = 1
    except TypeError as e:
        print(e)
    print(kept["row"][6], kept["mode"])


if __name__ == "__main__":
    main()
