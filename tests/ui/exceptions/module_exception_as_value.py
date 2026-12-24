class ParseError(ValueError):
    def __init__(self, line: int) -> None:
        super().__init__(f"line {line}")
        self.line: int = line


def later(line: int) -> ParseError:
    return ParseError(line)


def shown(error: ParseError) -> str:
    return str(error)
