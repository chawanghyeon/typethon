import argparse
import os


def recommendations() -> str:
    lines = ["examples:"]
    for name in ("one", "two"):
        lines.append(f"  %(prog)s --name {name}")
    return "\n".join(lines)


def version() -> str:
    return "1." + str(len(recommendations()))


def build() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="texts",
        description=recommendations().upper().replace("%(PROG)S", "it"),
        epilog=recommendations(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--name", default="x", help=f"a name for {version()} (default: %(default)s)")
    parser.add_argument("--home", default=os.environ.get("NO_SUCH_HOME", "nowhere"), help="where, else %(default)s")
    parser.add_argument("--version", action="version", version=f"%(prog)s {version()}")
    return parser


def parse(argv: list[str], prog: str | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog=prog, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("--count", type=int, default=2, help="how many times " + "again " * len(argv))
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("run", help=version())
    return parser.parse_args(argv)


def main() -> None:
    build().print_help()
    print(build().parse_args([]).home)
    try:
        build().parse_args(["--version"])
    except SystemExit as e:
        print("exit", e)
    print(parse(["--count", "3"], "given").count)
    print(parse(["run"]).command)
    for argv in [["--help"], ["run", "--help"], ["--count", "x"]]:
        try:
            parse(argv, "given")
        except SystemExit as e:
            print("exit", e)


if __name__ == "__main__":
    main()
