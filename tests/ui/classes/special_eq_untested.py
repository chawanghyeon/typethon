from dataclasses import dataclass


@dataclass
class Shape:  # noqa: PLW1641
    size: int

    def __eq__(self, other: object) -> bool:
        return self.size == 1


def main() -> None:
    print(Shape(1) == Shape(2))


if __name__ == "__main__":
    main()
