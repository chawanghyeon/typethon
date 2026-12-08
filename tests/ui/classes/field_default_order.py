from dataclasses import dataclass


@dataclass
class P:
    x: int = 0
    y: int


def main() -> None:
    print(P(1, 2))


if __name__ == "__main__":
    main()
