import re

PATTERN = re.compile("a", re.L)


def main() -> None:
    print(PATTERN.pattern)


if __name__ == "__main__":
    main()
