import argparse


def version() -> str:
    return "1"


def show(args) -> int:
    print(args.name)
    return 0


def add(args, extra: str) -> int:
    print(args.name, extra)
    return 0


def hidden(_args) -> int:
    return 0


def common(p: argparse.ArgumentParser, names: list[str]) -> None:
    p.add_argument("--name", default="x")
    p.add_argument("--kind", choices=names)


def build() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tool")
    parser.add_argument("--version", action="version", version=f"tool {version()}")
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("show", help=f"show {version()}")
    common(one, ["a", version()])
    one.set_defaults(func=show)
    two = sub.add_parser("hidden")
    two.set_defaults(func=hidden)
    return parser


def main() -> int:
    args = build().parse_args()
    add(args, "q")
    result: int = args.func(args)
    return result


if __name__ == "__main__":
    main()
