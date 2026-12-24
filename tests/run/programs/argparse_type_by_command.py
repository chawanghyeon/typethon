import argparse
import sys


def run(args: argparse.Namespace) -> int:
    print("run", args.data.upper() if args.data else "none", args.ids)
    return 0


def show(args: argparse.Namespace) -> int:
    print("show", "all" if args.data else "short", len(args.ids))
    return 0


def build() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tool")
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("run")
    one.add_argument("--data", help="the input")
    one.add_argument("--ids", type=int)
    one.set_defaults(func=run)
    two = sub.add_parser("show")
    two.add_argument("--data", action="store_true")
    two.add_argument("--ids", type=int, action="append", default=[])
    two.set_defaults(func=show)
    return parser


def main() -> None:
    for argv in (["run", "--data", "text", "--ids", "3"], ["run"], ["show"], ["show", "--data", "--ids", "1"]):
        args = build().parse_args(argv)
        code: int = args.func(args)
        print(args.command, code)
        if args.command == "run" and args.data is not None:
            print(len(args.data))
        elif args.command == "show":
            print(args.data, sum(args.ids), getattr(args, "data", False))
    sys.exit(0)


if __name__ == "__main__":
    main()
