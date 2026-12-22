from dataclasses import InitVar, dataclass


@dataclass
class P:
    x: int
    scale: InitVar[int]


def main() -> None:
    print(P(1, 2))


if __name__ == "__main__":
    main()
