import argparse


def add(args):
    print("add", args.text)
    return 0


def show(args):
    print("show", args.text)
    return 1


def label(args, width):
    return args.text.ljust(width) + "|"


def main():
    parser = argparse.ArgumentParser(prog="notes")
    parser.add_argument("command", choices=["add", "show"])
    parser.add_argument("text")
    args = parser.parse_args(["add", "milk"])
    handlers = {"add": add, "show": show}
    handler = handlers[args.command]
    print(label(args, 6))
    return handler(args)


if __name__ == "__main__":
    print(main())
