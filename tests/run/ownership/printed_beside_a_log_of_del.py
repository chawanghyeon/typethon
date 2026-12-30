LOG: list[str] = []


class Token:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __repr__(self) -> str:
        return f"<{self.n}>"

    def __del__(self) -> None:
        global LOG
        LOG.append(repr(self))


def make() -> Token:
    return Token(5)


def main() -> None:
    spare = [Token(1), Token(2)]
    spare.clear()
    print(len(LOG), LOG, spare, make())
    print(str(Token(7)), repr([Token(8)]))
    print(LOG)
    print([Token(9)], make().n)
    print(LOG)


if __name__ == "__main__":
    main()
