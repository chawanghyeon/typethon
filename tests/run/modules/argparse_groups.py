import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="grp")
    shape = parser.add_mutually_exclusive_group()
    shape.add_argument("--square", action="store_true")
    shape.add_argument("--circle", action="store_true")
    colors = parser.add_argument_group("colors", "choose colors")
    colors.add_argument("--fg", default="black")
    colors.add_argument("--bg", default="white")
    pick = parser.add_mutually_exclusive_group(required=True)
    pick.add_argument("--file")
    pick.add_argument("--url")
    for line in [["--file", "a"], ["--circle", "--url", "u", "--fg", "red"], ["--square", "--bg=blue", "--file=f"]]:
        args = parser.parse_args(line)
        print(args.square, args.circle, args.fg, args.bg, args.file, args.url)


if __name__ == "__main__":
    main()
