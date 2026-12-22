import argparse


def show(args: argparse.Namespace) -> None:
    print(args.name, args.count, args.ratio, args.verbose, args.level, args.tags, args.mode, args.output)


def main() -> None:
    parser = argparse.ArgumentParser(prog="tool", description="a tool")
    parser.add_argument("name")
    parser.add_argument("count", type=int, nargs="?", default=3)
    parser.add_argument("-r", "--ratio", type=float, default=0.5)
    parser.add_argument("-v", "--verbose", action="store_true")
    parser.add_argument("-l", "--level", action="count", default=0)
    parser.add_argument("-t", "--tag", dest="tags", action="append", default=[])
    parser.add_argument("--mode", choices=["fast", "slow"], default="fast")
    parser.add_argument("-o", "--output")
    show(parser.parse_args(["alpha"]))
    show(parser.parse_args(["alpha", "7", "-r", "2.25", "-vv", "-ll", "-t", "a", "--tag=b", "-ofile.txt"]))
    show(parser.parse_args(["--mode", "slow", "--verb", "--", "-weird-"]))
    show(parser.parse_args(["-t", "x", "beta", "-1"]))
    show(parser.parse_args(["beta", "--ratio=-4"]))
    args = parser.parse_args(["gamma", "5", "--output", "o"])
    names = [args.name, str(args.count)]
    names.append(args.output if args.output is not None else "none")
    print(names)
    print(args.tags, len(args.tags))


if __name__ == "__main__":
    main()
