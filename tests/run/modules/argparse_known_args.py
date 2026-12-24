import argparse


def report(args: argparse.Namespace, rest: list[str]) -> None:
    print(args.count, args.name, rest)


class Tool:
    def __init__(self, label: str) -> None:
        self.label: str = label

    def parse(self, argv: list[str]) -> argparse.Namespace:
        parser = argparse.ArgumentParser(prog="tool")
        parser.add_argument("path", nargs="?", default="here")
        parser.add_argument("-n", action="count", default=0)
        return parser.parse_args(argv)

    def run(self, argv: list[str]) -> None:
        args = self.parse(argv)
        print(self.label, args.path, args.n)


def main() -> None:
    parser = argparse.ArgumentParser(prog="split")
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--name")
    args, rest = parser.parse_known_args(["--count", "3", "--other", "x", "--name=n", "tail"])
    report(args, rest)
    args, rest = parser.parse_known_args([])
    report(args, rest)
    known = parser.parse_known_args(["--what"])[0]
    print(known.count)
    Tool("a").run(["-nn", "there"])
    Tool("b").run([])


if __name__ == "__main__":
    main()
