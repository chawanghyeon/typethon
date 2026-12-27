import copy
from dataclasses import dataclass

from typethon import own


@dataclass
class Group:
    name: str
    members: set[int]
    fixed: frozenset[int]


class Base:
    def __init__(self, held: own[set[int]]) -> None:
        self.held: set[int] = held


class Child(Base):
    pass


def twin_of(b: Base) -> Base:
    return copy.deepcopy(b)


def main() -> None:
    s = {16, 1, 2, 3, 4}
    print(s, s.copy(), copy.copy(s), copy.deepcopy(s), set(s))
    f = frozenset(s)
    print(f, copy.copy(f), copy.deepcopy(f))
    group = Group("g", {16, 1, 2, 3, 4}, f)
    twin = copy.deepcopy(group)
    twin.members.add(99)
    print(group, twin)
    rows = [{48, 5, 6, 7, 8}, {9}]
    print(copy.deepcopy(rows), rows)
    table = {"a": {16, 1, 2, 3, 4}}
    print(copy.deepcopy(table), table)
    big = set(range(0, 400, 16))
    for n in range(0, 300, 16):
        big.discard(n)
    print(big, copy.deepcopy(big), big.copy())
    other = twin_of(Child({16, 1, 2, 3, 4}))
    fixed = [f]
    print(other.held, copy.copy(fixed), copy.deepcopy((f, 1)), fixed)
    print(copy.deepcopy({frozenset([48, 5, 6, 7, 8]): 1}), copy.deepcopy({7, 15}), s.copy())


if __name__ == "__main__":
    main()
