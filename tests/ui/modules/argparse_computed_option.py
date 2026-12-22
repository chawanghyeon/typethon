import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="p")
    name = "--" + "verbose"
    parser.add_argument(name, action="store_true")
    parser.parse_args([])


if __name__ == "__main__":
    main()
