import copy


class ParseError(Exception):
    def __init__(self, line: int, text: str) -> None:
        super().__init__(f"line {line}: {text}")
        self.line: int = line


class Missing(ParseError):
    pass


class Doubled(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(f"no {name}")
        self.name: str = name


class Holder:
    def __init__(self) -> None:
        self.error: Missing = Missing(2, "x")
        self.others: list[Doubled] = [Doubled("a")]


def main() -> None:
    held = Holder()
    others = copy.deepcopy(held.others)
    print(others[0].name)
    try:
        raise held.error
    except ParseError as e:
        print(e.line, e)


if __name__ == "__main__":
    main()
