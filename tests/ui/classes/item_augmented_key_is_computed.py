from typing import Self

from typethon import inout


class Tally:
    def __init__(self) -> None:
        self.counts: dict[int, int] = {}

    def __getitem__(self, key: int) -> int:
        return self.counts.get(key, 0)

    def __setitem__(self: inout[Self], key: int, value: int) -> None:
        self.counts[key] = value


def main() -> None:
    t = Tally()
    words = ["a", "bb"]
    t[len(words[0])] += 1
    print(t[1])


if __name__ == "__main__":
    main()
