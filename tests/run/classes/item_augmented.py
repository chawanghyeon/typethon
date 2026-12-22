from typing import Self

from typethon import inout


class Tally:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def __getitem__(self, key: str) -> int:
        return self.counts.get(key, 0)

    def __setitem__(self: inout[Self], key: str, value: int) -> None:
        self.counts[key] = value


class Names:
    def __init__(self) -> None:
        self.names: dict[int, str] = {}

    def __getitem__(self, key: int) -> str:
        return self.names.get(key, "")

    def __setitem__(self: inout[Self], key: int, value: str) -> None:
        self.names[key] = value


def main() -> None:
    t = Tally()
    t["a"] += 2
    t["a"] += 3
    key = "b"
    t[key] += 1
    t["a"] -= 1
    t["c"] *= 5
    print(t["a"], t["b"], t["c"], t["zz"])
    n = Names()
    n[1] += "ab"
    n[1] += "c"
    print(n[1], n[2] == "")


if __name__ == "__main__":
    main()
