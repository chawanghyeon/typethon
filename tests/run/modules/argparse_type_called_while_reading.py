import argparse


class Point:
    def __init__(self, x: int, y: int) -> None:
        self.x: int = x
        self.y: int = y


def size(text: str) -> int:
    print("reading", text)
    if not text.isdigit():
        raise argparse.ArgumentTypeError(f"{text!r} is no size")
    return int(text)


def point(text: str) -> Point:
    left, right = text.split(",")
    return Point(int(left), int(right))


def make() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tool")
    parser.add_argument("--size", type=size, default=1)
    parser.add_argument("--near", type=size, nargs="?", const=7)
    parser.add_argument("--each", type=size, action="append")
    parser.add_argument("--pair", type=size, action="append", nargs=2)
    parser.add_argument("--more", type=size, action="extend", nargs="+", default=[5])
    parser.add_argument("--at", type=point)
    parser.add_argument("sizes", type=size, nargs="*")
    return parser


def attempt(argv: list[str]) -> None:
    parser = make()
    try:
        args = parser.parse_args(argv)
        print(args.size, args.near, args.each, args.pair, args.more, args.sizes)
        if args.at is not None:
            print(args.at.x, args.at.y)
    except SystemExit as e:
        print("exit", e.code)


def main() -> None:
    attempt([])
    attempt(["--size", "3", "--near", "--size", "4", "8", "9"])
    attempt(["--each", "1", "--pair", "2", "3", "--each", "4", "--pair", "5", "6", "--more", "7", "8", "--more", "9"])
    attempt(["--at", "1,2", "--near", "3", "--at", "4,5"])
    attempt(["--size", "bad", "--size", "3"])
    attempt(["--size", "bad", "--help"])
    attempt(["--each", "1", "--unknown", "--each", "bad"])


if __name__ == "__main__":
    main()
