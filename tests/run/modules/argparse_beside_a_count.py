import argparse
from itertools import count


def main() -> None:
    parser = argparse.ArgumentParser(prog="ids")
    parser.add_argument("--name", default="item")
    args = parser.parse_args([])
    ids = count(3)
    print(args.name, next(ids), next(ids))


if __name__ == "__main__":
    main()
