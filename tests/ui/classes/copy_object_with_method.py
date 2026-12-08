from dataclasses import dataclass


@dataclass
class Box:
    n: int


def main() -> None:
    b = Box(1)
    c = b.copy()


if __name__ == "__main__":
    main()
