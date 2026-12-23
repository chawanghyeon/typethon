import argparse


def shown(category: str) -> str:
    return category.upper()


def listed(category: str | None) -> str:
    return "all" if category is None else category


def drop(args: argparse.Namespace) -> None:
    print("drop", shown(args.category), args.limit)


def keep(args: argparse.Namespace) -> None:
    print("keep", listed(args.category), args.limit)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="spend")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", aliases=["a"])
    add.add_argument("category")
    add.add_argument("--limit", type=int, default=5)
    add.set_defaults(func=drop)
    show = commands.add_parser("list")
    show.add_argument("--category")
    show.add_argument("--limit", type=int)
    show.set_defaults(func=keep)
    report = commands.add_parser("report")
    report.add_argument("--category", default="none")
    report.add_argument("--limit", type=int, required=True)
    report.set_defaults(func=drop)
    return parser


def main() -> None:
    parser = build_parser()
    lines = [["add", "food"], ["a", "x", "--limit", "7"], ["list"], ["list", "--category", "y", "--limit", "1"]]
    lines.append(["report", "--limit", "2"])
    for line in lines:
        args = parser.parse_args(line)
        if args.command == "add" and args.limit > 0:
            print(shown(args.category), args.limit + 1)
        elif args.command in ("a", "report"):
            print(shown(args.category), args.limit * 2)
        else:
            print(listed(args.category), args.limit)
        match args.command:
            case "add" | "a":
                print("match", shown(args.category))
            case "list":
                print("match", listed(args.category))
            case _:
                print("match other", args.category)
        args.func(args)


if __name__ == "__main__":
    main()
