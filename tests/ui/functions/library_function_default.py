from collections.abc import Callable
from typing import Any
from urllib.request import Request, urlopen


class Client:
    def __init__(self, base: str, opener: Callable[..., Any] = urlopen) -> None:
        self.base: str = base
        self._opener = opener

    def get(self) -> bytes:
        with self._opener(Request(self.base), timeout=3.0) as response:
            return response.read()


def main() -> None:
    print(Client("x").base)


if __name__ == "__main__":
    main()
