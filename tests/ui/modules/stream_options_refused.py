import sys


def main() -> None:
    sys.stdout.reconfigure(encoding="latin-1")
    print("a")


def errors() -> None:
    sys.stderr.reconfigure(errors="mine")


def reading() -> None:
    sys.stdin.reconfigure(errors="replace")


def unknown() -> None:
    sys.stdout.reconfigure(buffering=1)


if __name__ == "__main__":
    main()
