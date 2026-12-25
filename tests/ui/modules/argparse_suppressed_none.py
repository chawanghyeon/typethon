import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="p")
    parser.add_argument("--log", nargs="?", default=argparse.SUPPRESS)
    args = parser.parse_args([])
    print(hasattr(args, "log"))


if __name__ == "__main__":
    main()
