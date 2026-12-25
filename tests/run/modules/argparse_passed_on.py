import argparse


def usage(parser: argparse.ArgumentParser, code: int) -> int:
    parser.print_usage()
    print(parser.prog)
    return code


def check(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.count < 0:
        parser.error("count is negative")
    print("count", args.count)


def read(parser: argparse.ArgumentParser, argv: list[str]) -> argparse.Namespace:
    return parser.parse_args(argv)


def titled(prog: str, count: int = 1) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=prog)
    parser.add_argument("--count", type=int, default=count)
    return parser


def main() -> None:
    first = titled("first")
    print(usage(first, 2))
    args = read(first, ["--count", "4"])
    check(first, args)
    try:
        check(first, read(first, ["--count", "-4"]))
    except SystemExit as e:
        print("exit", e)
    second = titled("second", count=7)
    print(usage(second, 3), second.parse_args([]).count)


if __name__ == "__main__":
    main()
