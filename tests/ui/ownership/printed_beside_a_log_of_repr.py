LOG: list[str] = []


class Token:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __repr__(self) -> str:
        global LOG
        LOG.append("shown")
        return f"<{self.n}>"


def main() -> None:
    spare = [Token(1)]
    print(LOG, spare)


if __name__ == "__main__":
    main()
