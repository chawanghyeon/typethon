"""Keep a list of notes."""

import argparse


def add(args):
    print("add", args.text, args.count)
    return 0


def show(args):
    print("show", args.all)
    return 1


def build_parser():
    parser = argparse.ArgumentParser(prog="notes", description=__doc__)
    commands = parser.add_subparsers(dest="command")
    first = commands.add_parser("add")
    first.add_argument("text")
    first.add_argument("--count", type=int, default=1)
    first.set_defaults(func=add)
    second = commands.add_parser("show")
    second.add_argument("--all", action="store_true")
    second.set_defaults(func=show)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 2
    return args.func(args)


if __name__ == "__main__":
    print(main(["add", "milk", "--count", "2"]), main(["show", "--all"]), main([]))
