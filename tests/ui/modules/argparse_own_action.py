from argparse import Action, ArgumentParser


class Shout(Action):
    pass


def main() -> None:
    parser = ArgumentParser(prog="p")
    parser.add_argument("word", action=Shout)
    parser.parse_args(["a"])


if __name__ == "__main__":
    main()
