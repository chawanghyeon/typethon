class Parser:
    class ParseError(Exception):
        pass

    class Token:
        def __init__(self, text: str) -> None:
            self.text: str = text

    def __init__(self, source: str) -> None:
        self.source: str = source

    def tokens(self) -> list["Parser.Token"]:
        if not self.source:
            raise self.ParseError("empty source")
        return [self.Token(part) for part in self.source.split()]


class LoudParser(Parser):
    def loud(self) -> str:
        if self.source.isupper():
            raise self.ParseError("already loud")
        return self.Token(self.source.upper()).text


def main() -> None:
    print([t.text for t in Parser("a b").tokens()])
    try:
        Parser("").tokens()
    except Parser.ParseError as e:
        print("error", e)
    print(LoudParser("hey").loud())
    try:
        print(LoudParser("HEY").loud())
    except Parser.ParseError as e:
        print("error", e)


if __name__ == "__main__":
    main()
