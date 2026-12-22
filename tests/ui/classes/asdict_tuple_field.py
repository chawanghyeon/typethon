from dataclasses import asdict, dataclass


@dataclass
class Point:
    xy: tuple[int, int]


def main() -> None:
    print(asdict(Point((1, 2))))


if __name__ == "__main__":
    main()
