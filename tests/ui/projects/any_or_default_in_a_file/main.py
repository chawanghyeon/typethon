from argparse import ArgumentParser

from tools import Command, model_of


def main() -> None:
    p = ArgumentParser()
    p.add_argument("name")
    print(Command(p.parse_args()).name, model_of('{"model": "A"}'))


if __name__ == "__main__":
    main()
