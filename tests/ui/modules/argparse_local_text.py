import argparse


def build(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=prog)
    parser.add_argument("--name", default="x")
    return parser


def main() -> None:
    print(build("p").parse_args([]).name)


if __name__ == "__main__":
    main()
