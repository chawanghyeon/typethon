from dataclasses import dataclass


@dataclass
class A:
    n: int
    EMPTY = ()


def main() -> None:
    print(A(1).n)


if __name__ == "__main__":
    main()
