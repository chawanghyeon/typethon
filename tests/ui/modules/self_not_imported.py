from dataclasses import dataclass


@dataclass
class P:
    x: int

    def moved(self) -> Self:
        return P(self.x + 1)


def main() -> None:
    print(P(1).moved().x)


if __name__ == "__main__":
    main()
