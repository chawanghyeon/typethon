class Failed(Exception):
    def __init__(self, text: str, code: int) -> None:
        super().__init__(text)
        self.code: int = code
        self.parts: list[str] = [text, "x"]

    @property
    def twice(self) -> int:
        return self.code * 2

    def told(self, end: str) -> str:
        return f"{self.code}{end}"


class Worse(Failed):
    pass


class Plain(Exception):
    pass


def shown(e: Exception) -> str:
    if isinstance(e, Failed):
        return f"{e.code} {e.parts} {e.twice} {e.told('!')} {e} {len(e.parts)}"
    return e.told("?") if isinstance(e, Worse) else str(e)


def kept(errors: list[Exception]) -> list[int]:
    return [e.code for e in errors if isinstance(e, Failed)]


def held(e: Exception | None) -> int:
    return e.code if isinstance(e, Failed) else -1


def main() -> None:
    print(shown(Failed("a", 1)))
    print(shown(Worse("b", 2)))
    print(shown(Plain("c")))
    print(kept([Failed("a", 1), ValueError("x"), Worse("b", 2)]))
    error: Exception = Worse("w", 4)
    print(held(None), held(error))
    try:
        raise Worse("d", 3)
    except (ValueError, Failed) as e:
        if isinstance(e, Failed) and e.code > 2:
            names = e.parts
            print(names)
            print(isinstance(e, Worse), repr(e))
        if not isinstance(e, Failed):
            print("other")


if __name__ == "__main__":
    main()
