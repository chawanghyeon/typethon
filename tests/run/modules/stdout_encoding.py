import sys


def main() -> None:
    print(sys.stdout.encoding, sys.stderr.encoding, sys.stdin.encoding)
    if sys.stdout.encoding.lower() != "utf-8":
        print("another encoding")
    print((sys.stdout.encoding or "ascii").upper())


if __name__ == "__main__":
    main()
