from dataclasses import dataclass


@dataclass
class Q:
    x: int

    @property
    def size(self) -> int:
        return self.x


def main() -> None:
    print(Q(1).size())


if __name__ == "__main__":
    main()
