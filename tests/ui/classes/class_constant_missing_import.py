from dataclasses import dataclass


@dataclass
class A:
    n: int
    NAME: ClassVar[str] = "a"


def main() -> None:
    print(A(1).NAME)


if __name__ == "__main__":
    main()
