import argparse

from typethon import inout


def add(args: inout[argparse.Namespace]) -> None:
    args.words.append("last")
    print("add", args.words)


def show(args: argparse.Namespace) -> None:
    print("show", args.words)


def main() -> None:
    parser = argparse.ArgumentParser(prog="tool")
    commands = parser.add_subparsers(dest="command", required=True)
    adding = commands.add_parser("add")
    adding.add_argument("words", nargs="+")
    adding.set_defaults(func=add)
    showing = commands.add_parser("show")
    showing.add_argument("words", nargs="*")
    showing.set_defaults(func=show)
    for line in (["add", "a", "b"], ["show", "c"], ["show"]):
        args = parser.parse_args(line)
        args.func(args)


if __name__ == "__main__":
    main()
