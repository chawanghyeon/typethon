import argparse
from argparse import ArgumentDefaultsHelpFormatter, RawDescriptionHelpFormatter


class WideFormatter(argparse.ArgumentDefaultsHelpFormatter, argparse.HelpFormatter):
    """Leaves more room for the options."""

    def __init__(self, *args, **kwargs):  # noqa: ANN002, ANN003, ANN204
        super().__init__(*args, **kwargs, max_help_position=50)


class NarrowFormatter(RawDescriptionHelpFormatter):
    def __init__(self, prog):  # noqa: ANN001, ANN204
        super().__init__(prog, max_help_position=12, width=60)


class BothFormatter(ArgumentDefaultsHelpFormatter, RawDescriptionHelpFormatter):
    pass


def fill(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("source", help="where the program reads the records it works on, a file or a folder of files")
    parser.add_argument("-o", "--output-directory", default="out", help="where the results go, made when it is missing")
    parser.add_argument("--limit", type=int, default=20, help="the most records to read")


def main() -> None:
    wide = argparse.ArgumentParser(prog="wide", description="Reads\n  records.", formatter_class=WideFormatter)
    fill(wide)
    wide.print_help()
    narrow = argparse.ArgumentParser(prog="narrow", description="Reads\n  records.", formatter_class=NarrowFormatter)
    fill(narrow)
    narrow.print_help()
    both = argparse.ArgumentParser(prog="both", description="Reads\n  records.", formatter_class=BothFormatter)
    fill(both)
    both.print_help()
    placed = argparse.ArgumentParser(
        prog="placed", formatter_class=lambda prog: argparse.HelpFormatter(prog, max_help_position=40, width=90)
    )
    fill(placed)
    placed.print_help()
    args = placed.parse_args(["records.txt", "--limit", "3"])
    print(args.source, args.output_directory, args.limit)


if __name__ == "__main__":
    main()
