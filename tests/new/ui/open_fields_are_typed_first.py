import argparse
from pathlib import Path


def run(args) -> int:
    return 0


def started(args: argparse.Namespace) -> None:
    args.func(args)
    print(args.size + 1, "a" + args.name, args.path.name, args.name.upper(), args.size < 3)
    print(args.path.read_text())


def main() -> None:
    args = argparse.Namespace(size=3, name="n", path=Path("a"))
    run(args)
    started(args)


if __name__ == "__main__":
    main()
