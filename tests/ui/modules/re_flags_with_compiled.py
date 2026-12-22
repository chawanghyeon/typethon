import re

WORD = re.compile(r"\w+")


def main() -> None:
    print(re.findall(WORD, "a b", re.I))


if __name__ == "__main__":
    main()
