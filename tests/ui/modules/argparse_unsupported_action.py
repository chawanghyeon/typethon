import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="p")
    parser.add_argument("--item", action="append_const", const=1)
    parser.parse_args([])


if __name__ == "__main__":
    main()
