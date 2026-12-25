class Api:
    def __init__(self, name: str | None = None) -> None:
        self._name = name
        self._pw = name
        self.n = 0

    def login(self, name: str, pw: str) -> None:
        self.n += len(name) + len(pw)

    def again(self) -> None:
        self.login(self._name, self._pw)


def main() -> None:
    a = Api("x")
    a.again()
    print(a.n)


if __name__ == "__main__":
    main()
