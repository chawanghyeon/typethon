import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="demo",
        description="Demonstrates the help text.\nSecond line.",
        epilog="See the manual.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("source", help="where to read from")
    parser.add_argument("-n", "--number", type=int, default=5, help="how many")
    parser.add_argument("--mode", choices=["a", "b"], default="a", help="the mode")
    parser.add_argument("-q", "--quiet", action="store_true", help="say less")
    parser.add_argument("--version", action="version", version="demo 1.2")
    print(parser.format_usage(), end="")
    print(parser.format_help(), end="")
    parser.print_usage()
    parser.print_help()
    sys.stdout.flush()
    try:
        parser.parse_args(["--help"])
    except SystemExit as e:
        print("exit", type(e).__name__)
    try:
        parser.parse_args(["--version"])
    except SystemExit as e:
        print("exit", type(e).__name__)


if __name__ == "__main__":
    main()
