from typing import Protocol


class Transport(Protocol):
    def request(self, method: str, **options: Missing) -> str: ...


class Client:
    def __init__(self, host: str, transport: Transport) -> None:
        self.host: str = host
        self.transport = transport

    def call(self, method: str) -> str:
        return self.transport.request(method) + self.host


def main() -> None:
    print(1 + "a")


if __name__ == "__main__":
    main()
