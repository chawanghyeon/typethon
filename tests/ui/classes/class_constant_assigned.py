from dataclasses import dataclass

LIMIT = 3


@dataclass
class Box:
    n: int
    CAP = LIMIT + 1

    def grow(self) -> None:
        self.CAP = 5


def main() -> None:
    b = Box(1)
    b.CAP = 5
    Box.CAP = 6
    Box.CAP += 1
    print(b.CAP)


if __name__ == "__main__":
    main()
