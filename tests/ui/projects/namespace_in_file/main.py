import argparse

from machine import Machine


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=1)
    print(Machine(parser.parse_args([])).size)


if __name__ == "__main__":
    main()
