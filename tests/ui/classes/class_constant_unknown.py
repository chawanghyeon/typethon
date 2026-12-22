from dataclasses import dataclass


@dataclass
class A:
    n: int
    K = 3


@dataclass
class B:
    n: int
    J = 4


def main() -> None:
    print(A.J, B.K, A(1).J)


if __name__ == "__main__":
    main()
