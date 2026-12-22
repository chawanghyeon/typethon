import argparse


def run(parser: argparse.ArgumentParser) -> None:
    parser.print_help()


def main() -> None:
    parser = argparse.ArgumentParser(prog="p")
    run(parser)


if __name__ == "__main__":
    main()
