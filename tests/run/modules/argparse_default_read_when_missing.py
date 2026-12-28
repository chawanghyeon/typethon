import argparse
import os


def size(text: str) -> int:
    if not text.endswith("k"):
        raise argparse.ArgumentTypeError("a size ends in k")
    return int(text[:-1]) * 1000


def make() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tool")
    parser.add_argument("--size", type=size, default="1k")
    parser.add_argument("--limit", type=size, default="none")
    parser.add_argument("--most", dest="limit", type=size)
    parser.add_argument("--port", type=int, default=os.environ.get("NO_SUCH_PORT", "eighty"))
    parser.add_argument("--rate", type=float, default=os.environ.get("NO_SUCH_RATE"))
    return parser


def attempt(argv: list[str]) -> None:
    try:
        args = make().parse_args(argv)
        print(args.size, args.limit, args.port, args.rate)
    except SystemExit as e:
        print("exit", e.code)


def commands(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="commands")
    parser.add_argument("--size", type=size, default="2k")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--size", type=size, default="3k")
    sub.add_parser("stop")
    args = parser.parse_args(argv)
    print(args.command, args.size)


def main() -> None:
    attempt(["--port", "1", "--limit", "3k", "--size", "2k"])
    attempt(["--port", "1", "--limit", "3k"])
    attempt(["--port", "1", "--most", "5k", "--rate", "2"])
    attempt(["--port", "1", "--size", "4k"])
    attempt(["--limit", "3k"])
    commands(["run"])
    commands(["stop"])


if __name__ == "__main__":
    main()
