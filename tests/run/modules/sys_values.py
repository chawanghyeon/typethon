import sys


def main() -> None:
    print(sys.maxsize, sys.platform == "win32", sys.platform == sys.platform)
    print(sys.maxsize - 1 < sys.maxsize)


if __name__ == "__main__":
    main()
