from typing import Any


def size(d: dict) -> int:
    return len(d)


def rows(d: list) -> int:
    return len(d)


def made() -> dict:
    return {"a": 1, "b": "c"}


def many() -> list[dict]:
    return [{"a": 1, "b": "c"}]


def main() -> None:
    held: dict[str, Any] = {"a": 1}
    x: dict = {"a": 1}
    y: list = [1, "a"]
    print(size(held), made(), many(), rows([1, "a"]), x, y)


if __name__ == "__main__":
    main()
