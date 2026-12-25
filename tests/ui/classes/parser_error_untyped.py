import argparse
import sys


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"wrong: {message}")
        sys.exit(3)


def main() -> None:
    parser = Parser(prog="tool")
    parser.add_argument("--count", type=int, default=1)
    args = parser.parse_args()
    print(args.count)


if __name__ == "__main__":
    main()
