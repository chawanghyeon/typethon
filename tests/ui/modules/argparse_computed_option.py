import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(prog="p")
    name = "--" + sys.platform
    parser.add_argument(name, action="store_true")
    parser.parse_args([])


if __name__ == "__main__":
    main()
