from collections import Counter


class Shelf:
    def __init__(self) -> None:
        self.sizes: dict[str, int] = {"a": 3, "b": 1}

    def size(self, name: str) -> int:
        return self.sizes[name]

    def ranked(self) -> list[str]:
        return sorted(self.sizes, key=self.size)


def main() -> None:
    counts = {"x": 2, "y": 5, "z": 1}
    print(max(counts, key=counts.get), min(counts, key=counts.get), sorted(counts, key=counts.get))  # type: ignore
    tally = Counter("abracadabra")
    print(max(tally, key=tally.get), sorted(["bb", "a", "CCC"], key=str.lower), sorted(["bb", "a"], key=len))  # type: ignore
    print(Shelf().ranked(), max(["b", "A"], key=str.upper))


if __name__ == "__main__":
    main()
