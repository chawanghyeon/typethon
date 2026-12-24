class ParseError(Exception):
    pass


class Token:
    def __init__(self, text: str) -> None:
        self.text: str = text


error = ParseError
Failure = ValueError
KNOWN = (KeyError, IndexError)
Word = Token


def parse(text: str) -> int:
    if not text:
        raise error("empty")
    if text == "?":
        raise Failure("unknown")
    return int(text)


def tried(text: str) -> str:
    try:
        return str(parse(text))
    except error as e:
        return f"{type(e).__name__}: {e}"
    except Failure as e:
        return f"{type(e).__name__}: {e}"


def found(table: dict[str, int], key: str) -> int:
    try:
        return table[key]
    except KNOWN:
        return -1


def shadowed(error: str) -> str:
    return error + "!"


def main() -> None:
    print([tried(text) for text in ["12", "", "?"]])
    print(found({"a": 1}, "a"), found({"a": 1}, "b"))
    print(shadowed("local"), Word("x").text)


if __name__ == "__main__":
    main()
