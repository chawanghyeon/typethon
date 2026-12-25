from abc import ABC, abstractmethod


class Endpoint(ABC):
    def __init__(self, host: str) -> None:
        self.host: str = host

    @property
    @abstractmethod
    def path(self) -> str: ...

    @property
    @abstractmethod
    def limit(self) -> int: ...

    def url(self) -> str:
        return f"{self.host}/{self.path}?limit={self.limit}"


class Users(Endpoint):
    path = "users"
    limit = 10


class Orders(Endpoint):
    path: str = "orders"
    limit = 20


def main() -> None:
    found: list[Endpoint] = [Users("a"), Orders("b")]
    for endpoint in found:
        print(endpoint.url())
    print(Users.path, Orders("c").path)


if __name__ == "__main__":
    main()
