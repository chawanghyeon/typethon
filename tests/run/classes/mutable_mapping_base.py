from collections.abc import Iterator, MutableMapping
from typing import Self

from typethon import inout


class LowerDict(MutableMapping[str, int]):
    def __init__(self) -> None:
        self.data: dict[str, int] = {}

    def __getitem__(self, key: str) -> int:
        return self.data[key.lower()]

    def __setitem__(self: inout[Self], key: str, value: int) -> None:
        self.data[key.lower()] = value

    def __delitem__(self: inout[Self], key: str) -> None:
        del self.data[key.lower()]

    def __iter__(self) -> Iterator[str]:
        yield from self.data

    def __len__(self) -> int:
        return len(self.data)


def main() -> None:
    d = LowerDict()
    d["A"] = 1
    d["b"] = 2
    print(len(d), d["a"], "B" in d, "c" in d, "c" not in d)
    print(d.get("B"), d.get("z"), d.get("z", 7) + 1, d.get("A", 7) + 1)
    for key, value in d.items():
        print(key, value)
    print([k for k in d.keys()], [v * 2 for v in d.values()])
    d.update({"C": 3, "a": 10})
    d.update([("D", 4)])
    print([k for k in d], d["A"])
    print(d.setdefault("E", 5), d.setdefault("a", 99), len(d))
    print(d.pop("b"), d.pop("b", 0), d.pop("b", None))
    try:
        d.pop("zz")
    except KeyError as e:
        print("missing", e)
    try:
        print(d["Q"])
    except KeyError as e:
        print("missing", e)
    print(d.popitem(), len(d))
    other = LowerDict()
    other.update(d)
    print(d == other, d != other)
    other["c"] = 0
    print(d == other)
    d.clear()
    print(len(d), d == other)
    try:
        d.popitem()
    except KeyError as e:
        print("empty", len(str(e)))


if __name__ == "__main__":
    main()
