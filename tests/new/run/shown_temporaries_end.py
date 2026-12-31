class Token:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __repr__(self) -> str:
        return f"<{self.n}>"

    def __del__(self) -> None:
        print("del", self.n)


def main() -> None:
    print([Token(1)])
    print("a")
    print(str([Token(2)]))
    print("b")
    print(f"{[Token(3)]}")
    print("c")
    print((Token(4), 1))
    print("d")
    print({1: Token(5)})
    print("e")
    x = len([Token(6)])
    print("f", x)


if __name__ == "__main__":
    main()
