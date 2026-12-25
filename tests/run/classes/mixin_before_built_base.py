from abc import ABC, abstractmethod
from dataclasses import dataclass


class Fetches(ABC):
    @abstractmethod
    def request(self, path: str) -> str: ...

    def fetch(self, name: str) -> str:
        return self.request("/items/" + name)

    def kind(self) -> str:
        return "fetches"


class Client:
    def __init__(self, base: str) -> None:
        self.base: str = base

    def request(self, path: str) -> str:
        return "GET " + self.base + path

    def kind(self) -> str:
        return "client"


class Api(Fetches, Client):
    def request(self, path: str) -> str:
        return "api " + self.base + path


class Timed(Fetches, Client):
    def __init__(self, base: str, limit: int) -> None:
        super().__init__(base)
        self.limit: int = limit

    def request(self, path: str) -> str:
        return f"{self.base}{path} in {self.limit}"


class Shouts:
    def shout(self, text: str) -> str:
        return text.upper()


@dataclass
class Named:
    name: str


class Person(Shouts, Named):
    def hello(self) -> str:
        return self.shout(self.name)


def bases(clients: list[Client]) -> list[str]:
    return [client.request("/x") for client in clients]


def main() -> None:
    api = Api("http://a")
    print(api.fetch("pen"), api.kind(), api.base)
    timed = Timed("http://b", 3)
    print(timed.fetch("cup"), timed.kind(), timed.limit)
    print(Person("ann").hello(), Person("bob").name)
    print(bases([Api("p"), Timed("q", 1), Client("r")]))


if __name__ == "__main__":
    main()
