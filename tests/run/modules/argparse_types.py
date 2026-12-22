import argparse
from pathlib import Path


def port(text: str) -> int:
    value = int(text)
    if value < 1 or value > 65535:
        raise argparse.ArgumentTypeError("port out of range")
    return value


def shout(text: str) -> str:
    return text.upper() + "!"


def make() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="types")
    parser.add_argument("--port", type=port, default=8080)
    parser.add_argument("--say", type=shout)
    parser.add_argument("--dir", type=Path, default=".")
    parser.add_argument("--ports", type=port, nargs="*")
    return parser


def main() -> None:
    parser = make()
    args = parser.parse_args([])
    print(args.port, args.say, args.dir, args.ports)
    args = parser.parse_args(["--port", "9000", "--say", "hi", "--dir", "/tmp/x", "--ports", "1", "2"])
    print(args.port, args.say, args.dir, args.ports)
    print(args.dir.name)
    if args.ports is not None:
        print(len(args.ports))


if __name__ == "__main__":
    main()
