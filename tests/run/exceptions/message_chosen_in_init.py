class ParseError(Exception):
    def __init__(self, path: str, line: int) -> None:
        if line < 0:
            super().__init__(path)
        elif line > 0:
            super().__init__(f"{path}:{line}")
        self.path: str = path


class Missing(KeyError):
    def __init__(self, key: str, count: int) -> None:
        self.count: int = count
        if count == 0:
            super().__init__(key)
        else:
            super().__init__(key, count)


class Tried(ValueError):
    def __init__(self, text: str) -> None:
        try:
            super().__init__(int(text))
        except ValueError:
            super().__init__()
        self.text: str = text


def check(kind: int) -> None:
    if kind < 3:
        raise ParseError("a.txt", kind - 1)
    if kind < 5:
        raise Missing("k", kind - 3)
    raise Tried("7" if kind == 5 else "seven")


def main() -> None:
    for kind in range(7):
        try:
            check(kind)
        except ParseError as e:
            print(e, repr(e), e.path)
        except Missing as e:
            print(e, repr(e), e.count)
        except Tried as e:
            print(f"[{e}]", repr(e), e.text)


if __name__ == "__main__":
    main()
