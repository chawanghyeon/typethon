from dataclasses import dataclass
from typing import Any, NamedTuple

from typethon import own


@dataclass
class Point:
    x: int
    y: float = 1.5
    name: str = "p"


class Pair(NamedTuple):
    a: int
    b: str = "b"


class Client:
    def __init__(self, host: str, *, port: int = 80, tags: own[list[str] | None] = None) -> None:
        self.host: str = host
        self.port: int = port
        self.tags: list[str] = tags or []

    def send(self, path: str, retries: int, **extra: Any) -> str:
        return f"{self.host}:{self.port}{path} {retries} {extra} {self.tags}"


def area(w: int, h: int = 2, *, scale: int) -> int:
    return w * h * scale


def attempt(options: dict[str, Any]) -> None:
    try:
        print(Point(**options))
    except TypeError as e:
        print("point", e)
    try:
        print(area(**options))
    except TypeError as e:
        print("area", e)
    try:
        print(area(3, **options))
    except TypeError as e:
        print("area 3", e)
    try:
        print(area(w=4, **options))
    except TypeError as e:
        print("area w", e)


def main() -> None:
    half: dict[str, Any] = {"a": 1}
    print(Pair(**half))
    try:
        print(Pair(2, **half))
    except TypeError as e:
        print(e)
    attempt({"x": 1, "name": "q"})
    attempt({"w": 2, "scale": 3})
    attempt({"scale": 3, "h": 5})
    attempt({})
    options: dict[str, Any] = {"port": 8080, "tags": ["a", "b"]}
    client = Client("h", **options)
    more: dict[str, Any] = {"retries": 3, "debug": True}
    print(client.send("/a", **more), len(options), len(more))
    sizes = {"w": 1, "h": 2, "scale": 3}
    print(area(**sizes))
    rows: list[dict[str, Any]] = [{"x": 1}, {"x": 2, "y": 3.5}]
    print([Point(**row) for row in rows])


if __name__ == "__main__":
    main()
