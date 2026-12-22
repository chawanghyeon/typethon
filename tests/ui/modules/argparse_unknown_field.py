import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="p")
    parser.add_argument("--count", type=int, default=1)
    args = parser.parse_args([])
    print(args.cuont)
    total: str = args.count
    print(total)


if __name__ == "__main__":
    main()
