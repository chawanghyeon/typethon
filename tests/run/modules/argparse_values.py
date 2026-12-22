import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="values")
    parser.add_argument("files", nargs="*")
    parser.add_argument("--pair", nargs=2, type=int)
    parser.add_argument("--ids", nargs="+", type=int, default=[9])
    parser.add_argument("--maybe", nargs="?", const="given", default="absent")
    parser.add_argument("--const", action="store_const", const=42)
    parser.add_argument("--off", action="store_false")
    parser.add_argument("--flag", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--rate", type=float, choices=[0.5, 1.5])
    parser.add_argument("--scale", type=int, default=2)
    parser.add_argument("--groups", action="append", nargs="+")
    args = parser.parse_args([])
    print(
        args.files, args.pair, args.ids, args.maybe, args.const, args.off, args.flag, args.rate, args.scale, args.groups
    )
    args = parser.parse_args(
        ["a", "b", "--pair", "1", "2", "--ids", "4", "5", "6", "--maybe", "--const", "--off", "--no-flag"]
    )
    print(args.files, args.pair, args.ids, args.maybe, args.const, args.off, args.flag)
    args = parser.parse_args(
        ["f", "--maybe", "x", "--flag", "--rate", "1.5", "--scale", "-3", "--groups", "a", "b", "--groups", "c"]
    )
    print(args.maybe, args.flag, args.rate, args.scale, args.groups)
    args = parser.parse_args(["q", "r", "--sc", "10", "--gr", "z"])
    print(args.scale, args.files, args.groups)
    if args.pair is None:
        print("no pair")


if __name__ == "__main__":
    main()
