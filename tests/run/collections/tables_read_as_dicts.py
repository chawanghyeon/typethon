import copy
import json
from collections import defaultdict
from typing import Self

from typethon import inout


def size(d: dict[str, list[int]]) -> int:
    return sum(len(v) for v in d.values())


class Box:
    def __init__(self) -> None:
        self.groups: dict[str, list[int]] = {}

    def add(self: inout[Self], k: str, v: int) -> None:
        self.groups.setdefault(k, []).append(v)

    def view(self) -> str:
        return str(dict(self.groups))


def main() -> None:
    groups = defaultdict(list)
    for k, v in [("a", 1), ("b", 2), ("a", 3)]:
        groups[k].append(v)
    print(dict(groups), f"{dict(groups)}", json.dumps(dict(groups)))
    print(size(dict(groups)), len(dict(groups)))
    plain = {"x": [1], "y": []}
    print(dict(plain), dict(plain) == plain)
    y = dict(sorted(copy.deepcopy(groups).items()))
    print(y)
    box = Box()
    box.add("a", 1)
    print(box.view())


if __name__ == "__main__":
    main()
