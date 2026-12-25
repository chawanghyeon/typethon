import argparse

WIDTH = 60


class Sized(argparse.HelpFormatter):
    def __init__(self, prog, width=100):
        super().__init__(prog, width=width)


def main() -> None:
    sized = argparse.ArgumentParser(prog="sized", formatter_class=Sized)
    sized.parse_args([])
    named = argparse.ArgumentParser(prog="named", formatter_class=lambda prog: argparse.HelpFormatter(WIDTH))
    named.parse_args([])


if __name__ == "__main__":
    main()
