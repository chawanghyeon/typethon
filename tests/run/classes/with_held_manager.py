from collections.abc import Callable
from typing import Self


class Client:
    def __init__(self, url: str) -> None:
        self.url: str = url

    def __enter__(self) -> Self:
        print("open", self.url)
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("close", self.url)

    def get(self, path: str) -> str:
        return f"{self.url}/{path}"


class Session:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> str:
        return self.name.upper()

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("end", self.name)


def fetch(factory: Callable[[str], Client], path: str) -> str:
    with factory("http://a") as client:
        return client.get(path)


def ping(factory: Callable[[str], Client]) -> None:
    with factory("http://b"):
        print("ping")


def main() -> None:
    print(fetch(Client, "x"))
    ping(Client)
    held = Client("http://c")
    with held as client:
        print(client.get("y"))
    made: Client = Client("http://d")
    with made:
        print("inside")
    session = Session("s")
    with session as shown:
        print(shown, session.name)


if __name__ == "__main__":
    main()
