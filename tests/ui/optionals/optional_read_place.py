from dataclasses import dataclass


@dataclass
class N:
    v: int


def value(x: N | None) -> int:
    return x.v if x is not None else -1


def main() -> None:
    n = N(5)
    print(value(n))


if __name__ == "__main__":
    main()
