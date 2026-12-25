import argparse
from dataclasses import dataclass


@dataclass
class Pair:
    left: str
    right: str


def pair(text: str) -> Pair:
    left, right = text.split("=")
    return Pair(left, right)


def show(args: argparse.Namespace) -> None:
    print(args.item.left, args.item.right)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="x")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("live")
    command = commands.add_parser("export")
    command.add_argument("item", type=pair)
    command.add_argument("--to", type=pair, required=True)
    args = parser.parse_args(argv)
    if args.command == "live":
        print("live")
    else:
        print(args.item)
        show(args)
        print(args.to.right)


if __name__ == "__main__":
    main(["live"])
    main(["export", "a=b", "--to", "c=d"])
