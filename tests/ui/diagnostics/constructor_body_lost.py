class Parser:
    def __init__(self, n: int) -> None:
        self.n: int = n

        def end(k: int) -> int:
            return k

        print(end(n))

        def end(k: int) -> int:
            return k + 1

        print(end(n))


class Reader:
    def __init__(self) -> None:
        try:
            print(int("x"))
        except ValueError as e:
            print(e)
        print(e)
        self.n: int = 1


def main() -> None:
    print(Parser(1).n, Reader().n)
    print(1 + "a")


if __name__ == "__main__":
    main()
