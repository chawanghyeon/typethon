import re


def views(text: str) -> str:
    return re.search("a(b+)", text).group(1)


class V:
    def __init__(self, text: str) -> None:
        self.v = re.search(
            "a(b+)",
            text
        ).group(1)


def at(text: str, i: int) -> str | None:
    return text[i] if i < len(text) else None


def is_u(text: str) -> bool:
    ch = at(text, 0)
    return ch in "uU"


def first(text: str) -> str:
    ch = at(text, 0)
    return ch


def main() -> None:
    print(views("xabbb"), V("abb").v, is_u("u"), first("q"))


if __name__ == "__main__":
    main()
