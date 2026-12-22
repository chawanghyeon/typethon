from dataclasses import dataclass


@dataclass
class P:
    x: int
    size: int

    @property
    def size(self) -> int:
        return self.x


def main() -> None:
    print(P(1, 2).size)


if __name__ == "__main__":
    main()
