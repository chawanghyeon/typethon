import argparse
from typing import Any

COMMANDS: dict[str, dict[str, Any]] = {
    "fetch": {"help": "get the pages", "receipts": True, "level": 2},
    "clean": {"help": "drop the pages", "receipts": False, "level": 5},
    "hidden": {"help": "", "receipts": False, "level": 0},
}
SIZE: dict[str, Any] = {"type": int, "default": 3, "help": "how many (default: %(default)s)"}
FLAGS = ("-v", "--verbose")
OPTIONS = [("--sort", "name"), ("--color", "red")]


class Limits:
    kinds = ("small", "large")


def show(args: argparse.Namespace) -> None:
    print("show", args.command)


def drop(args: argparse.Namespace) -> None:
    print("drop", args.command)


HANDLERS = {"fetch": show, "clean": drop}


def add_range(p: argparse.ArgumentParser, card: bool = True, prefix: str = "") -> None:
    p.add_argument(f"--{prefix}since")
    if not card:
        return
    p.add_argument("--card", action="store_true")


def build() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tables", formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    setattr(parser, "color", False)  # noqa: B010
    sub = parser.add_subparsers(dest="command", required=True)
    for at, (name, spec) in enumerate(sorted(COMMANDS.items())):
        if not spec["help"]:
            continue
        p = sub.add_parser(name, help=spec["help"])
        p.add_argument("--at", type=int, default=at)
        p.add_argument("--size", **SIZE)
        p.add_argument(*FLAGS, action="store_true")
        p.add_argument("--kind", choices=Limits.kinds, default="small")
        for option, default in OPTIONS:
            p.add_argument(option, default=f"{name}-{default}")
        if spec["receipts"]:
            p.add_argument("--receipt", type=int)
        add_range(p, card=spec["level"] > 3, prefix="un" if name == "clean" else "")
        p.set_defaults(func=HANDLERS[name])
    return parser


def main() -> None:
    parser = build()
    for argv in (["fetch", "--receipt", "4", "-v"], ["clean", "--card", "--unsince", "x", "--size", "9"]):
        args = parser.parse_args(argv)
        print(args.command, args.at, args.size, args.verbose, args.kind, args.sort, args.color)
        if args.command == "fetch":
            print(args.receipt, args.since)
        if args.command == "clean":
            print(args.card, args.unsince)
        args.func(args)
    for argv in (["--help"], ["clean", "--help"], ["fetch", "--card"], ["hidden"]):
        try:
            parser.parse_args(argv)
        except SystemExit as e:
            print("exit", e)


if __name__ == "__main__":
    main()
