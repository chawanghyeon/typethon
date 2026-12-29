from enum import Enum

Spots = frozenset[tuple[int, int]]


class Kind(Enum):
    BAR = "##"
    BOX = "##/##"

    def spots(self) -> Spots:
        return frozenset((y, x) for y, row in enumerate(self.value.split("/")) for x, _ in enumerate(row))


def size(spots: Spots) -> int:
    return len(spots)


def main() -> None:
    for kind in Kind:
        print(kind.name, sorted(kind.spots()), size(kind.spots()))


if __name__ == "__main__":
    main()
