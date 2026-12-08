from dataclasses import dataclass


@dataclass
class A:
    x: int = K


K = 5


def main() -> None:
    print(A())


if __name__ == "__main__":
    main()
