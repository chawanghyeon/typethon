import sys


def main() -> None:
    print(sys.getrefcount([]))


if __name__ == "__main__":
    main()
