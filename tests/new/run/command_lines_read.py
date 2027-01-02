import argparse
from collections.abc import Callable
from pathlib import Path
from typing import Literal


def even(text: str) -> int:
    value = int(text)
    if value % 2:
        raise argparse.ArgumentTypeError(f"{value} is odd")
    return value


def add(args: argparse.Namespace) -> int:
    limit: int = args.limit
    print("add", args.name, limit + 1)
    return limit


def drop(args: argparse.Namespace) -> int:
    print("drop", args.names, args.force)
    return 0


def made() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tool", description="Keeps things.", epilog="See the manual.")
    parser.add_argument("-v", "--verbose", action="count", default=0, help="say more")
    parser.add_argument("--version", action="version", version="%(prog)s 1.2")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND", help="what to do")
    one = commands.add_parser("add", help="add a thing", aliases=["a"])
    one.add_argument("name")
    one.add_argument("--limit", type=int, default=3, help="how many (default: %(default)s)")
    one.set_defaults(func=add)
    two = commands.add_parser("drop", help="drop things")
    two.add_argument("names", nargs="+", metavar="NAME")
    two.add_argument("-f", "--force", action="store_true")
    two.set_defaults(func=drop)
    return parser


def tried(parser: argparse.ArgumentParser, words: list[str]) -> None:
    try:
        args = parser.parse_args(words)
    except SystemExit as stop:
        print(words, "stops with", stop.code)
        return
    print(args)


def ran(words: list[str]) -> None:
    args = made().parse_args(words)
    func: Callable[[argparse.Namespace], int] = args.func
    print(args.verbose, args.command, func(args))


def values() -> None:
    parser = argparse.ArgumentParser(prog="values", exit_on_error=False)
    parser.add_argument("--path", type=Path, default=Path("here"))
    parser.add_argument("--mode", choices=["fast", "slow"], default="fast")
    parser.add_argument("--even", type=even)
    parser.add_argument("--size", type=int, nargs=2, metavar=("W", "H"))
    parser.add_argument("--tag", action="append", default=[])
    parser.add_argument("--part", action="extend", nargs="*")
    parser.add_argument("--level", type=int, nargs="?", const=7, default=1)
    parser.add_argument("--cache", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--quiet", dest="loud", action="store_false")
    parser.add_argument("rest", nargs="*", type=float)
    args = parser.parse_args(["--path", "a/b", "--even", "4", "--size", "3", "5", "1.5", "2", "--no-cache"])
    path: Path = args.path
    size: list[int] = args.size
    rest: list[float] = args.rest
    mode: Literal["fast", "slow"] = args.mode
    print(path.name, sum(size), rest, mode, args.cache, args.loud, args.level, args.tag, args.part)
    args = parser.parse_args("--tag a --tag=b --part x y --part z --level --quiet --mode slow".split())
    print(args.tag, args.part, args.level, args.loud, args.mode, args.rest)
    for words in (["--even", "3"], ["--size", "1"], ["--level", "x"]):
        try:
            parser.parse_args(words)
        except argparse.ArgumentError as error:
            print(error.argument_name, error.message, error)


def groups() -> None:
    parser = argparse.ArgumentParser(prog="groups")
    shown = parser.add_argument_group("output", "how it is shown")
    shown.add_argument("--wide", action="store_true", help="use the whole line")
    either = parser.add_mutually_exclusive_group(required=True)
    either.add_argument("--json", action="store_const", const="json", dest="form")
    either.add_argument("--text", action="store_const", const="text", dest="form")
    print(parser.format_usage(), end="")
    parser.print_help()
    tried(parser, ["--json", "--wide"])
    tried(parser, ["--json", "--text"])
    tried(parser, [])


def main() -> None:
    made().print_help()
    ran(["-vv", "add", "pen", "--limit", "9"])
    ran(["drop", "-f", "a", "b"])
    tried(made(), ["drop"])
    tried(made(), ["--version"])
    tried(made(), ["add", "x", "--lim", "two"])
    tried(made(), ["add", "-h"])
    values()
    groups()
    found, rest = made().parse_known_args(["add", "x", "--other", "1"])
    print(found.name, rest)


if __name__ == "__main__":
    main()
