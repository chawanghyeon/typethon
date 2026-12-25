import argparse


def login(args: argparse.Namespace) -> None:
    print(args.name)


def main() -> None:
    first = argparse.ArgumentParser(prog="first")
    first.add_argument("--name")
    login(first.parse_args([]))
    second = argparse.ArgumentParser(prog="second")
    second.add_argument("--name")
    login(second.parse_args([]))


if __name__ == "__main__":
    main()
