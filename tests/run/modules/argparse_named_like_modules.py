import argparse
import csv
import io


def write(path: str) -> None:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow([path])
    print(out.getvalue().strip())


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--csv", default="a")
    p.add_argument("--time", type=int, default=3)
    args = p.parse_args()
    if args.csv:
        write(args.csv)
    print(args.time)


if __name__ == "__main__":
    main()
