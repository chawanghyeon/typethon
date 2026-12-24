import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="spend")
    parser.add_argument("--amount", type=int)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("add").add_argument("--amount")
    print(parser.parse_args().command)


if __name__ == "__main__":
    main()
