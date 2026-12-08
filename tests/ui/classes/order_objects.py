from dataclasses import dataclass


@dataclass
class P:
    x: int


def main() -> None:
    print(P(1) < P(2))


if __name__ == "__main__":
    main()
