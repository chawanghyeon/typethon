import argparse


def adds_none(subparsers: argparse._SubParsersAction) -> None:
    print("never called")


def shown(args: argparse.Namespace, name: str) -> None:
    print(getattr(args, name))


def renamed(args: argparse.Namespace) -> None:
    for key in ("name",):
        setattr(args, key, "x")


def read(parser: argparse.ArgumentParser) -> None:
    print(parser.args)


def main() -> None:
    parser = argparse.ArgumentParser(prog="p")
    parser.add_argument("--name")
    args = parser.parse_args([])
    shown(args, "name")
    renamed(args)
    read(parser)


if __name__ == "__main__":
    main()
