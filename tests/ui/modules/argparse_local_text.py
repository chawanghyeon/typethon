import argparse


def build(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=prog)
    parser.add_argument("--name", default="x")
    return parser


def main() -> None:
    prog = input()
    print(build(prog).parse_args([]).name)


if __name__ == "__main__":
    main()
