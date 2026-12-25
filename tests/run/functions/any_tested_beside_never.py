import json
from typing import Any


def text_like(value: Any) -> bool:
    return isinstance(value, (str, bytes, bytearray, memoryview))


def listed(value: Any) -> bool:
    return isinstance(value, (list, tuple, set, frozenset))


def size(data: bytes | str) -> int:
    if isinstance(data, (bytes, memoryview)):
        return len(data)
    return -len(data)


def main() -> None:
    values: list[Any] = json.loads('["a", [1], {"k": 2}, 3]')
    for value in values:
        print(text_like(value), listed(value))
    print(size(b"abc"), size("ab"))


if __name__ == "__main__":
    main()
