import re


def shown(pattern_text: str) -> str:
    found = re.search(r"\w[\w' \n]*", pattern_text)
    return "none" if found is None else repr(found)


def main() -> None:
    print(shown("short"))
    print(shown("a" * 48), shown("a" * 49), shown("a" * 80))
    print(shown("it's " + "b" * 60))
    print(shown("한" * 60))
    print(shown("c" * 47 + "\n" * 5))


if __name__ == "__main__":
    main()
