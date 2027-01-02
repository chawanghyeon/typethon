import argparse
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn


class Both(argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter):
    pass


class Wide(argparse.HelpFormatter):
    def __init__(self, prog: str) -> None:
        super().__init__(prog, max_help_position=40, width=100)


class Loud(argparse.HelpFormatter):
    def _get_default_metavar_for_optional(self, action: argparse.Action) -> str:
        return f"<{action.dest}>"

    def _split_lines(self, text: str, width: int) -> list[str]:
        return [line.upper() for line in super()._split_lines(text, width)]


class Strict(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        print("refused:", message)
        self.print_usage(sys.stdout)
        raise SystemExit(4)


def filled(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("source", help="where it is read from")
    parser.add_argument("--output", default="out.txt", help="where it goes")
    parser.add_argument("-n", type=int, default=2, help="how many times, which is told here at some length to wrap the line")


def shaped() -> None:
    makers: list[Callable[[str], argparse.HelpFormatter]] = [
        Both,
        Wide,
        Loud,
        argparse.RawTextHelpFormatter,
        argparse.MetavarTypeHelpFormatter,
        lambda prog: argparse.HelpFormatter(prog, width=60, indent_increment=4),
    ]
    for maker in makers[:4]:
        parser = argparse.ArgumentParser(prog="shape", description="One.\n  Two.", formatter_class=maker)
        filled(parser)
        parser.print_help()
    parser = argparse.ArgumentParser(prog="shape", formatter_class=makers[4])
    parser.add_argument("--size", type=int)
    parser.add_argument("where", type=float)
    parser.print_help()
    parser = argparse.ArgumentParser(prog="shape", formatter_class=makers[5])
    filled(parser)
    parser.print_help()


def refused() -> None:
    parser = Strict(prog="strict")
    parser.add_argument("--size", type=int)
    try:
        parser.parse_args(["--size", "big"])
    except SystemExit as stop:
        print(stop.code)


def shared() -> None:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--debug", action="store_true", help="tell more")
    logs = common.add_argument_group("logs")
    logs.add_argument("--log", default="a.log")
    parser = argparse.ArgumentParser(prog="shared", parents=[common], conflict_handler="resolve")
    parser.add_argument("--log", default="b.log", help="kept in %(default)s")
    parser.set_defaults(mode="plain", debug=True)
    print(parser.parse_args([]), parser.get_default("log"), parser.get_default("mode"))
    parser.print_help()


def read_from_files() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "words.txt"
        path.write_text("last one\n--size\n3\n")
        parser = argparse.ArgumentParser(prog="files", fromfile_prefix_chars="@")
        parser.add_argument("--size", type=int)
        parser.add_argument("rest", nargs="*")
        print(parser.parse_args(["first", "@" + str(path)]))


def mixed() -> None:
    parser = argparse.ArgumentParser(prog="mixed", argument_default=argparse.SUPPRESS)
    parser.add_argument("--flag", action="store_true")
    parser.add_argument("--name")
    parser.add_argument("first")
    parser.add_argument("rest", nargs="*", type=int)
    print(parser.parse_intermixed_args(["a", "1", "--flag", "2", "3"]))
    args = parser.parse_args(["a", "-5", "--", "4"], argparse.Namespace(kept=True))
    print(args, "name" in args, hasattr(args, "flag"), getattr(args, "kept", False), vars(args)["first"])
    vars(args)["more"] = 1
    print(sorted(vars(args)), vars(args).get("gone"), {name: str(value) for name, value in vars(args).items()})
    del vars(args)["more"]
    args.extra = [1, 2]
    setattr(args, "first", "b")
    print(args == argparse.Namespace(extra=[1, 2], kept=True, first="b", rest=[-5, 4]), args)


def told_wrong() -> None:
    parser = argparse.ArgumentParser(prog="wrong")
    parser.add_argument("--size")
    try:
        parser.add_argument("--size")
    except argparse.ArgumentError as error:
        print(error)
    for words, how in ((["--a", "b"], "store"), (["--c"], "unknown")):
        try:
            parser.add_argument(*words, action=how)
        except (ValueError, TypeError) as error:
            print(type(error).__name__)
    print(parser.add_argument("--kept", type=int, default=3, help="x").dest)


def main() -> None:
    shaped()
    refused()
    shared()
    read_from_files()
    mixed()
    told_wrong()


if __name__ == "__main__":
    main()
