import argparse


def add(args: argparse.Namespace) -> None:
    print("add", args.items, args.force)


def remove(args: argparse.Namespace) -> None:
    print("remove", args.target, args.force)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vcs")
    parser.add_argument("--debug", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    first = commands.add_parser("add", aliases=["a"], help="add things")
    first.add_argument("items", nargs="+")
    first.add_argument("-f", "--force", action="store_true")
    first.set_defaults(func=add)
    second = commands.add_parser("remove", help="remove a thing")
    second.add_argument("target")
    second.add_argument("-f", "--force", action="store_true")
    second.set_defaults(func=remove)
    return parser


def main() -> None:
    parser = build_parser()
    for line in [["add", "x", "y"], ["--debug", "a", "-f", "z"], ["remove", "gone", "--force"], ["remove", "-f", "t"]]:
        args = parser.parse_args(line)
        print(args.command, args.debug)
        args.func(args)


if __name__ == "__main__":
    main()
