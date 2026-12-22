import os


def wrong() -> int:
    return "a"


def uses_os() -> str:
    return os.getcwd()


def main() -> None:
    print(wrong())


if __name__ == "__main__":
    main()
