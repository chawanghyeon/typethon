from __future__ import annotations


class Entry:
    def __init__(self, size: int) -> None:
        self.size: int = size

    def __lt__(self, other: Entry) -> bool:
        return self.size < other.size


class Journal:
    def __init__(self, sizes: tuple[int, ...]) -> None:
        self.sizes: tuple[int, ...] = sizes

    def items(self) -> list[tuple[str, Entry]]:
        return [("a", Entry(size)) for size in self.sizes]


def main() -> None:
    journal = Journal((5, 1))
    for name, entry in sorted(journal.items()):
        print(name, entry.size)


if __name__ == "__main__":
    main()
