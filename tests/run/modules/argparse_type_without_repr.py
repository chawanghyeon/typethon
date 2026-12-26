import argparse


class Point:
    def __init__(self, x: int, y: int) -> None:
        self.x: int = x
        self.y: int = y


def point(text: str) -> Point:
    left, right = text.split(",")
    return Point(int(left), int(right))


def main() -> None:
    parser = argparse.ArgumentParser(prog="plot")
    parser.add_argument("--at", type=point, required=True)
    args = parser.parse_args(["--at", "3,4"])
    print(args.at.x, args.at.y)


if __name__ == "__main__":
    main()
