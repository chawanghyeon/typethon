import argparse


class Notes:
    @classmethod
    def add(cls, args) -> None:
        print("add", args.text)


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="notes")
    parser.add_argument("text")
    args = parser.parse_args(argv)
    Notes.add(args)


if __name__ == "__main__":
    main(["milk"])
