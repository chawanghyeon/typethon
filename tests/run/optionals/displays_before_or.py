from typing import Any


def size(d: dict[str, Any] | None) -> int:
    return 0 if d is None else len(d)


def main() -> None:
    print(size({} or None))
    print(size({"a": 1} or None))


if __name__ == "__main__":
    main()
