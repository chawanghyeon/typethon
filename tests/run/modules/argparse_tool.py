"""Keep a list of notes.

notes add TEXT
"""

import argparse
import os
import sys
import textwrap
from enum import Enum
from pathlib import Path

__version__ = "1.4"
LEVELS = {"low": 1, "high": 9}
FORMATS = ["json", "text"]


class Exit(Enum):
    OK = 0
    FAILED = 3


class Shown(argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter):
    pass


def pair(text: str) -> tuple[str, ...]:
    if "=" not in text:
        raise argparse.ArgumentTypeError("must be KEY=VALUE")
    return tuple(text.split("=", 1))


def add_output(parser: argparse.ArgumentParser, default: str = "text") -> None:
    group = parser.add_argument_group("output")
    group.add_argument("--format", choices=FORMATS, default=default, help="how to print")
    group.add_argument("-v", "--verbose", action="store_const", const=2, default=1, dest="level", help="say more")
    group.add_argument("-q", "--quiet", action="store_const", const=0, dest="level", help="say less")


def run_add(args: argparse.Namespace) -> int:
    print("add", args.text, args.level, args.format, args.set, args.tags)
    return 0


def run_list(args: argparse.Namespace) -> int:
    if args.limit is None:
        return Exit.FAILED.value
    print("list", args.limit, args.pretty, args.format, args.dir)
    return 0


def about() -> None:
    print("about", __version__)


def build_parser() -> argparse.ArgumentParser:
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--dir", type=Path, default=Path("notes"), help="where the notes are")
    parser = argparse.ArgumentParser(
        prog="notes",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(f"""\
            It ends with {Exit.FAILED.value} when a note is missing.
            """),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--user", default=os.environ.get("NOTES_USER", "nobody"), help="who writes")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    add = commands.add_parser("add", parents=[shared], help="add a note")
    add.add_argument("text")
    add.add_argument("--set", type=pair, action="append", default=[])
    add.add_argument("--tags", nargs="+", action="extend")
    add.set_defaults(func=run_add)
    add_output(add)
    show = commands.add_parser("list", parents=[shared], help="show the notes")
    for name in ("limit", "offset"):
        first = 0 if name == "offset" else None
        show.add_argument(f"--{name}", type=int, help=f"the {name}, %(default)s", default=first)
    show.add_argument("--pretty", action="store_true", default=True)
    show.add_argument("--plain", action="store_false", dest="pretty")
    show.set_defaults(func=run_list)
    add_output(show, default="json")
    commands.add_parser("about").set_defaults(func=lambda args: about())
    parser.allow_abbrev = False
    return parser


def main(argv: list[str] | None = None) -> int | None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 1
    print(args.user, getattr(args, "pretty", True), getattr(args, "tags", None))
    return args.func(args)


if __name__ == "__main__":
    for line in (
        "",
        "add hi -v -q --set a=1 --set b=2=3 --tags x y --tags z",
        "add hi -q -v",
        "list --limit 3 --plain",
        "list --pretty",
        "about",
        "add",
    ):
        try:
            print("->", main([word for word in line.split()]))
        except SystemExit as e:
            print("exit", e.code)
    sys.exit(0)
