import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="p")
    parser.add_argument("--count", type=int, default=1)
    args, rest = parser.parse_known_args([])
    print(args.count, rest)


if __name__ == "__main__":
    main()
