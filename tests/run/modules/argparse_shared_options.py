import argparse

LOCAL_NAME = ".log"
GLOBAL_NAME = ".log-global"
SPORTS = {"tennis", "golf", "chess"}
LEVELS = {"low": 1, "mid": 5, "high": 9}


def parse_markets(value: str) -> list[str]:
    return [part for part in value.split(",") if part != ""]


def add_verbose(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--verbose", action="store_true")


def build() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shared")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(sp: argparse.ArgumentParser, word: str = "root") -> None:
        sp.add_argument("--global", dest="everywhere", action="store_true", help=f"use {GLOBAL_NAME}, not {LOCAL_NAME}")
        sp.add_argument("--place", default=word)

    add = sub.add_parser("add")
    add.add_argument("--sport", choices=sorted(SPORTS), default="golf")
    add.add_argument("--level", choices=list(LEVELS), default="low")
    add.add_argument("--other", choices=tuple(LEVELS.keys()))
    add.add_argument("--markets", type=parse_markets, default=["h2h"])
    add_common(add)
    find = sub.add_parser("find")
    add_common(find, word="here")
    for child in sub.choices.values():
        child.add_argument("--json", action="store_true", help="write JSON")
    for name, child in sub.choices.items():
        child.add_argument("--as", dest="shown", default=name)
    for child in (add, find):
        add_verbose(child)
    sub.choices["find"].add_argument("--deep", action="store_true")
    return parser


def main() -> None:
    parser = build()
    for argv in [["add", "--markets", "a,b", "--json"], ["add", "--level", "high", "--verbose"]]:
        args = parser.parse_args(argv)
        if args.command == "add":
            print(args.sport, args.level, args.other, args.markets, args.place, args.json, args.shown, args.verbose)
    args = parser.parse_args(["find", "--global", "--deep"])
    if args.command == "find":
        print(args.everywhere, args.place, args.json, args.shown, args.deep)
    for argv in [["add", "--help"], ["find", "--help"], ["add", "--sport", "darts"]]:
        try:
            parser.parse_args(argv)
        except SystemExit as e:
            print("exit", e)


if __name__ == "__main__":
    main()
