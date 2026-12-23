class Bad:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __str__(self) -> str:
        if self.n < 0:
            raise ValueError("negative")
        return "bad " + str(self.n)

    def __repr__(self) -> str:
        return "Bad" + str(self)


def main() -> None:
    print(Bad(1))
    try:
        print("before", Bad(-1), "after")
    except ValueError as err:
        print("caught", err)
    try:
        print([Bad(2)], Bad(-2))
    except ValueError as err:
        print("caught", err)


if __name__ == "__main__":
    main()
