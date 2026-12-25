"""Top."""

import argparse


class Box:
    """A box.

    Holds things.
    """


def build(args: argparse.Namespace) -> None:
    """Build the thing."""
    print("build", args.name)


def plain() -> int:
    return 1


def pair(d: dict[str, int]) -> tuple[int, int]:
    d2 = dict(d)
    d2["a"], d2["b"] = d["a"] + 1, len(d)
    return d2["a"], d2["b"]


def main() -> None:
    print(repr(Box.__doc__), repr(build.__doc__), plain.__doc__, __doc__)
    parser = argparse.ArgumentParser(prog="x", description=__doc__)
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("build", help=build.__doc__)
    p.add_argument("name")
    p.set_defaults(func=build)
    args = parser.parse_args(["build", "n"])
    args.func(args)
    parser.print_help()
    print(pair({"a": 1}))


if __name__ == "__main__":
    main()
