import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="p")
    parser.add_argument("source", type=argparse.FileType("r"))
    parser.parse_args(["-"])


if __name__ == "__main__":
    main()
