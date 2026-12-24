from collections import defaultdict
from typing import Self

from typethon import inout


class Tally:
    def __init__(self) -> None:
        self.n: int = 0
        self.calls: int = 0

    def __iadd__(self: inout[Self], k: int) -> Self:
        self.n += k
        self.calls += 1
        return self


def main() -> None:
    tallies: defaultdict[str, Tally] = defaultdict(Tally)
    for word in ["a", "bb", "a", "ccc", "bb", "a"]:
        tallies[word] += len(word)
    for word, tally in tallies.items():
        print(word, tally.n, tally.calls)
    print(len(tallies))


if __name__ == "__main__":
    main()
