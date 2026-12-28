from dataclasses import dataclass

from typethon import own


@dataclass
class Size:
    width: int


class Case:
    def __init__(self, sizes: own[list[Size]]) -> None:
        self.sizes: list[Size] = sizes

    def __del__(self) -> None:
        print("case", self.sizes[0] == self.sizes[-1])


class Shelf:
    def __len__(self) -> int:
        return len(CASES)


CASES = [Case([Size(3), Size(4), Size(3)])]


def main() -> None:
    print("end", len(Shelf()))


if __name__ == "__main__":
    main()
