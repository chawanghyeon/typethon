from dataclasses import dataclass


@dataclass
class P:
    x: int

    @property
    def size(self) -> int:
        return self.x


@dataclass
class Q:
    size: int


def main() -> None:
    print(P(1).size, Q(2).size)


if __name__ == "__main__":
    main()
