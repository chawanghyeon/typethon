import json
from typing import Any


def show(name: str, size: int = 1, *, tag: str = "") -> str:
    return name * size + tag


def main() -> None:
    texts = {"name": "a", "tag": "b"}
    print(show(**texts))
    data: Any = json.loads('{"name": "a"}')
    print(show(**data))
    numbers = {1: "a"}
    print(show("a", **numbers))
    print(show("a", **json.loads("{}")))


if __name__ == "__main__":
    main()
