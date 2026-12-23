import json
from typing import Any


def is_set(value: Any) -> bool:
    return isinstance(value, set)


def paired(value: Any) -> bool:
    return isinstance(value, (list, tuple))


def main() -> None:
    data = json.loads("[1, 2]")
    print(is_set(data), paired(data))


if __name__ == "__main__":
    main()
