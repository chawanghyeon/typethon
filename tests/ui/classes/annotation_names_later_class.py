from dataclasses import dataclass


def make() -> P:
    return P(1)


@dataclass
class P:
    x: int


def main() -> None:
    print(make().x)


if __name__ == "__main__":
    main()
