import argparse


def made() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="store")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add")
    add.add_argument("value", type=int)
    for name in ("name", "label"):
        commands.add_parser(name).add_argument("value")
    commands.add_parser("many").add_argument("value", nargs="*")
    return parser


def main() -> None:
    parser = made()
    print(parser.parse_args(["add", "3"]))
    print(parser.parse_args(["name", "ann"]))
    print(parser.parse_args(["label", "b"]), parser.parse_args(["many", "a", "b"]))
    print(parser.parse_args(["add", "3"]) == parser.parse_args(["add", "3"]))
    print(parser.parse_args(["add", "3"]) == parser.parse_args(["name", "3"]))


if __name__ == "__main__":
    main()
