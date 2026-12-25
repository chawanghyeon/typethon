from urllib.parse import unquote, unquote_plus


def read(text: str, encoding: str) -> str:
    return unquote(text, encoding=encoding)


def main() -> None:
    print(unquote("caf%E9", encoding="latin-1"), unquote("caf%C3%A9", "utf-8"))
    print(repr(unquote("a%FFb", errors="replace")), repr(unquote("a%FFb", errors="ignore")))
    print(unquote("%80uro+é%20x", encoding="cp1252"))
    print(unquote_plus("a+b%26c+%E9", encoding="iso-8859-1"), unquote_plus("no+escape", errors="strict"))
    print(read("%A3", "latin-1"), read("%C2%A3", "utf-8"), unquote("%C3%A9", None, None))  # type: ignore
    try:
        unquote("a%FF", errors="strict")
    except UnicodeDecodeError as e:
        print(e)


if __name__ == "__main__":
    main()
