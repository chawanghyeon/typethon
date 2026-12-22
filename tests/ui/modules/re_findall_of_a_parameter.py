import re


def all_of(pattern: re.Pattern[str], text: str) -> list[str]:
    return pattern.findall(text)


def main() -> None:
    print(all_of(re.compile("a"), "banana"))


if __name__ == "__main__":
    main()
