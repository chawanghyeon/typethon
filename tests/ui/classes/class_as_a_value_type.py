class Client:
    def __init__(self, url: str) -> None:
        self.url: str = url


def connect(kind: type[Client], url: str) -> str:
    return kind(url).url


def fail(kind: type[ValueError]) -> None:
    raise kind("bad")


def main() -> None:
    print(connect(Client, "a"))
    fail(ValueError)


if __name__ == "__main__":
    main()
