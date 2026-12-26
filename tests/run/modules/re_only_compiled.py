import re

WORD = re.compile(r"(\w+)-(?P<rest>\d*)", re.IGNORECASE)


def main() -> None:
    print(WORD.pattern, WORD.groups, WORD.flags)


if __name__ == "__main__":
    main()
