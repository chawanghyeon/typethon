import copy


class Coded(Exception):
    def __init__(self, text: str, code: int = 1) -> None:
        super().__init__(text)
        self.text: str = text
        self.code: int = code


class Fatal(Coded):
    def __init__(self, text: str) -> None:
        super().__init__(text, 7)


class Limited(Exception):
    def __init__(self, text: str, limit: int = 1) -> None:
        super().__init__(text)
        self.limit: int = limit


class Holder:
    def __init__(self) -> None:
        self.fatal: Fatal = Fatal("fatal")
        self.limited: Limited = Limited("limited", 3)


def main() -> None:
    held = Holder()
    try:
        raise copy.deepcopy(held.fatal)
    except Fatal as e:
        print(e, e.text, e.code)
    try:
        raise copy.deepcopy(held.limited)
    except Limited as e:
        print(e, e.limit)
    print(held.fatal.code, held.limited.limit)


if __name__ == "__main__":
    main()
