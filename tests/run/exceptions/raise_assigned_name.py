class ParseError(Exception):
    def __init__(self, line: int) -> None:
        super().__init__("parse")
        self.line: int = line


def again() -> None:
    try:
        raise ParseError(1)
    except ParseError as e:
        print(e.line)
        e = ParseError(2)
        raise e


def main() -> None:
    try:
        again()
    except ParseError as e:
        print("again", e, e.line)


if __name__ == "__main__":
    main()
