from typing import Self

from typethon import inout


class Tally:
    def __init__(self) -> None:
        self.counts: dict[int, int] = {}

    def __getitem__(self, key: int) -> int:
        return self.counts.get(key, 0)

    def __setitem__(self: inout[Self], key: int, value: int) -> None:
        self.counts[key] = value


def size(word: str) -> int:
    print("size of", word)
    return len(word)


def main() -> None:
    t = Tally()
    words = ["a", "bb"]
    t[len(words[0])] += 1
    t[size(words[1])] += 2
    t[size(words[1])] *= 3
    print(t[1], t[2])


if __name__ == "__main__":
    main()
