import argparse


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="raw",
        usage="%(prog)s [options] FILE",
        description="Line one\n  indented line two",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        add_help=False,
    )
    parser.add_argument("file", metavar="FILE", help="a file named %(metavar)s")
    parser.add_argument("-k", "--key", metavar="K", help="the key, default %(default)s")
    parser.add_argument(
        "--long-option-name-that-is-long",
        type=int,
        help="xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
    )
    parser.print_help()
    print(parser.format_usage(), end="")


if __name__ == "__main__":
    main()
