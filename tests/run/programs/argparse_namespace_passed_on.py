import argparse
from dataclasses import dataclass


@dataclass
class Client:
    name: str


def limits(args: argparse.Namespace) -> list[str]:
    found = [str(args.limit)]
    if args.account is not None:
        found.append(f"account {args.account + 1}")
    return found


def listed(client: Client, args: argparse.Namespace) -> int:
    print(client.name, "list", limits(args))
    return 0


def searched(client: Client, args: argparse.Namespace) -> int:
    print(client.name, "search", args.query, limits(args))
    return 1


def asked(client: Client, args: argparse.Namespace) -> int:
    print(client.name, "ask", [n * 2 for n in args.account or []])
    return 2


def counted(args: argparse.Namespace) -> None:
    print("count", args.account.upper())


def build() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mail")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, function in (("list", listed), ("search", searched)):
        one = commands.add_parser(name)
        one.add_argument("--account", type=int)
        one.add_argument("--limit", type=int, default=10)
        if name == "search":
            one.add_argument("query")
        one.set_defaults(func=function)
    ask = commands.add_parser("ask")
    ask.add_argument("--account", type=int, action="append")
    ask.set_defaults(func=asked)
    count = commands.add_parser("count")
    count.add_argument("account")
    return parser


def main() -> None:
    client = Client("me")
    for argv in ("list", "list --account 3", "search --limit 2 word", "ask --account 1 --account 2", "ask", "count x"):
        args = build().parse_args(argv.split())
        if args.command == "count":
            counted(args)
            continue
        code: int = args.func(client, args)
        print(code)


if __name__ == "__main__":
    main()
