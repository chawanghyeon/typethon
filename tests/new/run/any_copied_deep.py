import copy
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class Box:
    rows: list[Any]
    more: dict[str, Any]


def main() -> None:
    d: dict[str, Any] = {"k": [1, [2]], "t": (1, [2])}
    e = copy.deepcopy(d)
    e["k"][1].append(3)
    print(d, e)
    b = Box([[1]], d)
    c = copy.deepcopy(b)
    c.rows[0].append(9)
    c.more["k"].append(4)
    print(b, c)
    given = asdict(b)
    given["rows"][0].append(5)
    given["more"]["k"][1].append(6)
    print(b, given)
    xs = copy.deepcopy([1, 2])
    xs.append(3)
    print(xs)


if __name__ == "__main__":
    main()
