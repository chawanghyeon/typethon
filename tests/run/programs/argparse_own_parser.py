import argparse
import sys
from typing import NoReturn


class CliError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code: int = code


class Parser(argparse.ArgumentParser):
    """Own errors."""

    _json: bool = False

    def error(self, message: str) -> NoReturn:
        if type(self)._json:
            print("json", message)
        err = CliError(3, message)
        print(f"oops {self.prog}: {err}")
        self.print_usage(sys.stdout)
        raise SystemExit(err.code)


class Loud(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        sys.stdout.write("error: %s\n" % message)  # noqa: UP031
        self.print_help()
        sys.exit(2)


class Same(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        print("before")
        super().error(message)


def build() -> argparse.ArgumentParser:
    p = Parser(prog="t")
    p.add_argument("--n", type=int, default=2)
    subs = p.add_subparsers(dest="cmd", parser_class=Parser)
    a = subs.add_parser("add")
    a.add_argument("x", type=int)
    inner = a.add_subparsers(dest="deep", parser_class=type(a))
    inner.add_parser("one")
    return p


def attempt(argv: list[str]) -> None:
    p = build()
    try:
        args = p.parse_args(argv)
        print(args.n, args.cmd)
    except SystemExit as e:
        print("exit", e.code)


def main() -> None:
    attempt(["--n", "4"])
    attempt(["--n", "x"])
    Parser._json = True
    attempt(["add", "y"])
    attempt(["add"])
    attempt(["add", "3", "two"])
    p = build()
    p.print_usage(sys.stdout)
    p.print_help(file=sys.stdout)
    print(p.prog)
    q = Loud(prog="loud", description="hello")
    q.add_argument("name")
    try:
        q.parse_args([])
    except SystemExit as e:
        print(e.code)
    try:
        q.error("mine")
    except SystemExit as e:
        print(e.code)
    r = Same(prog="same")
    try:
        r.parse_args(["zz"])
    except SystemExit as e:
        print(e.code)


if __name__ == "__main__":
    main()
