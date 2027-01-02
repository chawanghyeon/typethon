import sys


def main() -> None:
    print(sys.exc_info(), sys.nothing)
    sys.stdout = sys.stderr
    sys.setrecursionlimit(5)
    sys.exit(1 > 0)


if __name__ == "__main__":
    main()
