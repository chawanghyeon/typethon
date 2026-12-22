import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="p")
    parser.add_argument("--count", type=int, default="many")
    parser.parse_args([])


if __name__ == "__main__":
    main()
