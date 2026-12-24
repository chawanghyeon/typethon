import typing as t
from typing import (
    AbstractSet,
    Counter,
    DefaultDict,
    Deque,
    FrozenSet,
    Match,
    MutableMapping,
    Text,
)


def kept(a: Deque[int], b: DefaultDict[str, int], c: Text, m: Match[str] | None) -> FrozenSet[int]:
    print(len(b), c, m is None)
    return frozenset(a)


def counted(a: MutableMapping[str, int], b: t.Deque[int], names: AbstractSet[str]) -> Counter[str]:
    found: Counter[str] = t.Counter()
    for name in a:
        if name in names:
            found[name] += len(b)
    return found


def main() -> None:
    print(kept(t.Deque([1]), DefaultDict(int), "x", None), counted({"a": 1}, t.Deque([2, 3]), {"a"}))


if __name__ == "__main__":
    main()
