from dataclasses import dataclass


@dataclass
class Size:
    width: int
    height: int = 2


def main() -> None:
    print(Size.__doc__)
    print(Size(1))


if __name__ == "__main__":
    main()
