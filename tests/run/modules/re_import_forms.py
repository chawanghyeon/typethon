import re as regex
from re import IGNORECASE, Pattern, error, sub
from re import compile as rx

WORD = rx(r"[a-z]+", IGNORECASE)


def first(pattern: Pattern[str], text: str) -> str:
    match = pattern.search(text)
    return "none" if match is None else match.group()


def replaced(text: str) -> str:
    sub = "-"
    return text.replace(" ", sub)


def main() -> None:
    print(regex.escape("a.b"))
    print(first(WORD, "12 Ab c"))
    print(sub(r"\s+", " ", "a   b \n c"))
    print(replaced("a b"))
    try:
        print(regex.findall(r"\d", "1a2"))
    except error as e:
        print(e)


if __name__ == "__main__":
    main()
