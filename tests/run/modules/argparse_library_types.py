import argparse
from datetime import date
from decimal import Decimal


def main() -> None:
    p = argparse.ArgumentParser(prog="t")
    sub = p.add_subparsers()
    sub.required = True
    sub.dest = "cmd"
    a = sub.add_parser("a")
    a.add_argument("start", type=date.fromisoformat)
    a.add_argument("--price", type=Decimal, default="1.50")
    for argv in [["a", "2024-01-02"], ["a", "2023-11-05", "--price", "0.1"], ["a", "x"], []]:
        try:
            args = p.parse_args(argv)
        except SystemExit as stop:
            print("stopped", stop.code)
            continue
        print(args.cmd, args.start.year, args.price + 1)


if __name__ == "__main__":
    main()
