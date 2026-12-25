import argparse


def build() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tool")
    parser.add_argument("--json", action="store_true", help="write JSON")
    parser.add_argument("--level", type=int, default=argparse.SUPPRESS, help="how much")
    parser.add_argument("--secret", default="s", help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)
    show = sub.add_parser("show", help="show it")
    show.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="write JSON")
    show.add_argument("name", nargs="?", default=argparse.SUPPRESS)
    sub.add_parser("list", help="list them")
    return parser


def quiet() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="quiet", argument_default=argparse.SUPPRESS)
    parser.add_argument("--size", type=int)
    parser.add_argument("--fast", action="store_true")
    parser.add_argument("--tag", action="append")
    return parser


def tell(argv: list[str]) -> None:
    found = quiet().parse_args(argv)
    print(getattr(found, "size", 1), getattr(found, "fast", False), hasattr(found, "tag"))
    if hasattr(found, "tag"):
        print(len(found.tag))


def main() -> None:
    parser = build()
    for argv in [["show"], ["--json", "show"], ["show", "--json", "x"], ["--level", "3", "list"]]:
        args = parser.parse_args(argv)
        print(args.command, args.json, args.secret, hasattr(args, "level"), getattr(args, "level", 7))
        if hasattr(args, "name"):
            print("name", args.name)
        try:
            print("level", args.level + 1)
        except AttributeError as e:
            print(e)
    parser.print_help()
    tell([])
    tell(["--size", "4", "--fast", "--tag", "a", "--tag", "b"])


if __name__ == "__main__":
    main()
