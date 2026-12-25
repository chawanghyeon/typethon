import argparse


def positive(value) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def main() -> None:
    parser = argparse.ArgumentParser(prog="tool")
    parser.add_argument("--count", type=positive, default=1)
    args = parser.parse_args()
    print(args.count)


if __name__ == "__main__":
    main()
