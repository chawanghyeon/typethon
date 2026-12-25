import json
from typing import Any


class Node:
    def __init__(self, name: str) -> None:
        self.name = name


def is_data(value: Any) -> bool:
    return isinstance(value, (bytes, bytearray, memoryview))


def is_node(value: Any) -> bool:
    return isinstance(value, Node)


def main() -> None:
    data: Any = json.loads("[1]")
    print(is_data(data), is_node(data), Node("a").name)


if __name__ == "__main__":
    main()
