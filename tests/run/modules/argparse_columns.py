import argparse
import os


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="wide",
        description="Copies every file that was named on the command line, in the order in which it was named.",
        epilog="A well-known long-winded text.",
    )
    parser.add_argument("source", help="where the files are read from, a folder or an archive")
    parser.add_argument("target", nargs="*")
    parser.add_argument("x", help=" ")
    parser.add_argument("-n", "--number", type=int, default=5, help="how many of them, %(default)s unless it is given")
    parser.add_argument("--a-very-long-option-name", metavar="VALUE", help="an option whose name fills its column")
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--slow", action="store_true", help="takes its time")
    choice.add_argument("--fast", action="store_true")
    group = parser.add_argument_group("more", "Options that are seldom given, and that are shown in a group")
    group.add_argument("--mode", choices=["read", "write"], help="100%% of the mode")
    for columns in ("200", "100", "80", "50", "34", "24"):
        os.environ["COLUMNS"] = columns
        print(columns)
        parser.print_help()
        print(parser.format_usage(), end="")


if __name__ == "__main__":
    main()
