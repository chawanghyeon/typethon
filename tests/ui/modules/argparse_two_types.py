import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="spend")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add")
    add.add_argument("amount", type=int)
    show = commands.add_parser("list")
    show.add_argument("--amount")
    args = parser.parse_args()
    print(args.amount)


if __name__ == "__main__":
    main()
